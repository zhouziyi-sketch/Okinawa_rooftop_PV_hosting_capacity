"""Fetch official open files individually. Respect access controls and never replace an existing file."""
import argparse,csv,hashlib,io,re,ssl,sys,time,zipfile
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler,build_opener
from urllib.error import HTTPError, URLError
sys.dont_write_bytecode=True
import config as cfg

def allowed(url):
    q=urlparse(url)
    ok={'www.okiden.co.jp','gis.pref.okinawa.jp','www.pref.okinawa.jp','www.pref.okinawa.lg.jp',
        'www.enecho.meti.go.jp','www.meti.go.jp','www.data.jma.go.jp','adaptation-platform.nies.go.jp',
        'nlftp.mlit.go.jp','www.gsi.go.jp','service.gsi.go.jp','repos.env.go.jp'}
    return (q.scheme=='https' and q.hostname in ok and q.port in (None,443) and not q.username and
            not q.password and not re.search(r'sign[-_]?in|login|captcha|challenge|paywall',url,re.I))

class PublicOnly(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):raise ValueError('restricted_redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def kind(data,k,name):
    head=data[:500000].lower()
    if k=='pdf' and data.startswith(b'%PDF-'):return True
    if k in ['zip','xlsx'] and data.startswith(b'PK'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return any(x.endswith('workbook.xml')for x in z.namelist()) if k=='xlsx' else len(z.namelist())>0
    if k=='csv':
        return (b'<html' not in head and b'<!doctype' not in head and b',' in head and
                re.search(rb'20\d\d/\d{1,2}/\d{1,2}',head) is not None)
    if k!='html':return False
    if re.search(rb'<input[^>]+password|id=["\x27]captcha|class=["\x27]g-recaptcha|verify you are human|access denied|payment required|just a moment|cf-chl-',head):
        return False
    return b'<table' in head and (b'2025' in head if name=='sales_2025.html' else b'</table' in head)

def main(all_files=False,only=None):
    cfg.RAW.mkdir(exist_ok=True,parents=True)
    with (cfg.DATA/'official_download_manifest.csv').open(encoding='utf-8-sig')as f:jobs=list(csv.DictReader(f))
    op=build_opener(PublicOnly)
    with (cfg.RAW/'access_log.csv').open('a',encoding='utf-8',newline='') as f:
        write=csv.writer(f)
        if f.tell()==0:write.writerow(['utc','filename','purpose','url','http','bytes','sha256','archive_sha256','comparison','status'])
        for x in jobs:
            if only and x['filename']!=only:continue
            if not only and not all_files and x['purpose']=='check':continue
            url=x['url']
            name=x['filename']
            target=cfg.RAW/name
            status='not_retrieved'
            base=x['archive_sha256']
            digest='';http='';size=0;match='unavailable'
            try:
                if not allowed(url) or Path(name).name!=name:raise ValueError('invalid_location')
                if target.exists():
                    content=target.read_bytes()
                    status='existing'
                else:
                    with op.open(url,timeout=25) as src:
                        http=src.status
                        if http!=200 or not allowed(src.url):raise ValueError('unavailable')
                        content=src.read(240000001)
                    if len(content)>240000000:raise ValueError('size_limit')
                    status='downloaded'
                size=len(content)
                if not kind(content,x['format'],name):raise ValueError('unexpected_format_or_restriction')
                digest=hashlib.sha256(content).hexdigest()
                match=('match' if digest==base else 'different') if base else 'no_archive'
                if status=='downloaded':
                    if match=='different':
                        target=cfg.RAW/'other_editions'/name
                        target.parent.mkdir(exist_ok=True)
                    if not target.exists():
                        with target.open('xb')as stream:stream.write(content)
            except HTTPError as e:
                http=e.code;status='http_error'
                e.close()
            except URLError as e:status='url_error_'+type(e.reason).__name__
            except ValueError as e:status=str(e) if str(e).isidentifier() else 'invalid_response'
            except Exception as e:status='failed_'+type(e).__name__
            write.writerow([datetime.now(timezone.utc).isoformat(),name,x['purpose'],url,http,size,digest,base,match,status])
            f.flush()
            print(name,http,status,match,flush=True)
            if status not in ['existing','downloaded'] or match=='different':
                print('Check the official source and edition. Continue with other files. Do not bypass access controls.',flush=True)
            time.sleep(.35)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--all',action='store_true',help='Also check optional source and reference files.')
    cli.add_argument('--only',help='Request only one listed filename.')
    args=cli.parse_args()
    main(args.all,args.only)

