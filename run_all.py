"""Default: aggregate reconstruction. --originals recomputes chronological model outputs."""
import argparse,sys
sys.dont_write_bytecode=True
import config as cfg

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--originals',action='store_true',help='Use original utility files in data_raw. Requires Node.js.')
    cli.add_argument('--licensed',action='store_true',help='Rebuild roof inputs using the authorized inventory and matching irradiance.')
    cli.add_argument('--private-maps',action='store_true',help='Also write licensed layers locally.')
    opt=cli.parse_args()
    if opt.private_maps and not opt.licensed:cli.error('--private-maps requires --licensed')
    cfg.modules('tables_io solar generation allocation population groups balance maps prepare')
    import balance,prepare,generation,allocation,population,groups
    if opt.originals:
        cfg.modules('dispatch chronology')
        cfg.OUT=cfg.PRIVATE/'original_results'
    if opt.licensed:cfg.OUT=cfg.STOCK/'results'
    cfg.OUT.mkdir(exist_ok=True,parents=True)
    if opt.originals:
        prepare.supply()
    if opt.originals or opt.licensed:
        prepare.solar_inputs()
    if opt.licensed:
        if 'annual_sun' not in cfg.NEW:raise FileNotFoundError('Supply the municipal irradiation CSV.')
        cfg.modules('geometries datum audit_land licensed')
        import licensed
        paths=list(cfg.SHEETS.glob('T47*/\u5efa\u7269\u9762.shp'))
        if not paths:paths=list(cfg.SHEETS.glob('T47*/building.shp'))
        if len(paths)!=41:raise ValueError('Expected 41 licensed map sheets')
        licensed.aggregate_licensed(paths,cfg.GRID,cfg.EXCLUSIONS,cfg.RASTER,cfg.STOCK,opt.private_maps)
        cfg.REBUILT.update('rooftop_totals town_roofs footprint_groups tilt_runs municipal_tiers type_tiers window_tiers rank_blocks card_counts island_counts island_density'.split())
    elif 'monthly_sun' in cfg.NEW:generation.yields()
    else:
        from tables_io import save,read
        save(read('specific_yield'),'specific_yield')
    g,m=allocation.aggregate()
    future=population.projections(g,m)
    if opt.originals:
        import chronology
        chronology.simulate(cfg.inputs(),cfg.REPLAY,g,future)
    balance.dispatch_tables(g,future,cfg.REPLAY if opt.originals else None)
    groups.groups()
    prepare.station_results(not (opt.originals or opt.licensed))
    balance.outputs(opt.originals,opt.licensed)
    print('Completed:',len(g),'grids,',len(m),'municipalities.')
    print('Dispatch:', 'solved from original observations' if opt.originals else 'archived model results')
    print('Read coverage.csv for source-dependent omissions.')

if __name__=='__main__':main()

