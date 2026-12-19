# Grid hosting capacity limits rooftop photovoltaic deployment on the islands of Okinawa

This study compares annual rooftop photovoltaic (PV) generation with the electricity that 11 isolated grids can accommodate. For fiscal 2025 (April 2025 to March 2026, Japan Standard Time), the 488,792 retained footprints yield 5.877 TWh against 8.639 TWh of demand. A chronological model limits annual curtailed PV to 5%. The largest grid can host 522.09 MW at the fitted thermal minimum and 2,023.95 MW with a 285 MW minimum and 2 kWh of storage per kW. We also test five population pathways.

## Quick start

Extract the archive in a new directory. Use CPython 3.12 and activate a virtual environment. The installation needs access to the listed packages. Subsequent aggregate calculations run offline. The tests used Windows, Python 3.12.10 and Node.js 24.24.0. Node is only needed for the chronological solver. On the test machine the default analysis took about 6 seconds, the utility run about 19 seconds and the combined licensed and chronological run about 73 seconds. Download, installation and rendering times are additional.

~~~sh
python -m venv .venv
# Activate .venv in your shell before installing dependencies
python -m pip install -r requirements.txt
python run_all.py
python 09_render_reference_maps.py
~~~

On Windows PowerShell the activation command is `.\.venv\Scripts\Activate.ps1`. On a POSIX shell use `source .venv/bin/activate`. The optional last command creates 12 reference maps, including the locator. Geographic tables use WKT in EPSG 6683. Read the long geometry fields with pandas or raise the CSV field size limit.

| Run | Input and output | What it reproduces |
| --- | --- | --- |
| Aggregate, offline | 32 input files in `data/` to 33 CSV files in `results/` | All numeric cells of S1-S3 and S5-S8, the ground portion of S4 and permitted data for Figures 1-5. Dispatch is based on archived model results. |
| Original observations | 32 utility files in `data_raw/` plus the public inputs to `private/original_results/` | Refits minima and solves S1, S5, S7 and S8 from observed demand and PV. Restores the source-dependent curves. The satellite part of S4 separately needs the original geographic raster. |
| Licensed inventory | Locally authorized sources and study inputs to `private/reconstructed/results/` | Reconstructs the roof inventory and fine-scale plots. Combine with `--originals` for both stages. |

Read `coverage.csv` in the selected output directory. Blank cells indicate unavailable or suppressed observations. The public inputs cannot support a complete independent reconstruction of every source series, map or individual rank. Repeat runs replace generated outputs. Use a fresh copy when changing inputs. Keep `data_raw/`, `private/` and all working copies containing external data local.

## Files and interpretation

`config.py` resolves all paths from the package root. `run_all.py` coordinates the numbered modules in `src/`. Stage 00 prepares local sources, 01 computes roof capacity, 02 calculates solar yield, 03 allocates demand, 04 and 05 solve dispatch and hosting, 06 projects demand, 07 forms deployment groups, 08 builds tables, and 09 creates map layers. The two JavaScript solvers run through Node.js. `data_dictionary.csv` describes every input column and each mode's output CSV columns. Column units distinguish fractions from percentages.

Grid and municipal roof totals are separate. The FY2024 sales weights allocate prefectural electricity demand to 11 grids. Within each grid, FY2025 municipal demand sets the weights. Taketomi spans Ishigaki and Hateruma. Hateruma uses Taketomi's population ratio. Feed-in ratios use the original statistical denominator. The flag for a value below the reporting limit distinguishes a plotting placeholder from a true zero. Each pathway uses its own 2025 population. Annual self-sufficiency is potential PV generation divided by demand, before curtailment.

`parameters.csv` gives scalar sources and page or cell locations, including 11 allocation weights, two official scenarios, roof coefficients and four annual reference quantities from S6. These annual quantities support the offline calculations. Individual monthly and half-hourly utility records are absent. Baseline capacity is 3,879.404877 MW. Increasing packing from 0.737 to 0.837 gives 4,405.782744 MW, displayed as 4,406 MW in S3.

| Results | Files and interpretation |
| --- | --- |
| Tables S1 and S2 | `S1` has MWh and fractions before display rounding. `S2` has four incremental groups. Sum them for the island total. Range endpoints have the precision of the printed table. A displayed minimum of zero means less than 0.1 kW. |
| S3 | Rows 1-5 are baseline, 8 and 15 degree tilt, then packing plus and minus 0.1. Rows 6-10 give the prefectural comparison and the two study and two alternative size totals. Rows 11-12 give prefectural ratios with and without 318 unresolved outlines. Rows 13-20 pair the 1.10 and 1.15 irradiance divisors for ratio, count above unity, hosting capacity and occupied share. |
| S4 | `S4` contains ground observations, normals and anomalies. The satellite columns stay blank without the original annual geographic raster. |
| S5-S7 | `S5` gives all three annual limits. `S6` and `historical` give calibration metrics. `S7` includes four storage levels, historic floors and the alternative PV reconstructions. |
| S8 | `grid_projections` has five pathways, 11 grids and four years. `S8` gives 2050 central, minimum and maximum results. |
| Figure 1 | `grid_balance`, `F1d_bins` and `F1d_distribution` provide the numerical series. Nine size-bin totals are suppressed to avoid disclosure by direct reading or subtraction. The locator is public. Building maps require a license. |
| Figure 2 | `F2bc`, `F2d`, `F2e` and `municipal_layers` cover municipal and grid ratios, ranking and cards. Voltage shares come from METI. `F2a_day`, `F2a_month` and the sales segments of `F2a_annual` and `F2a_structure` need original utility files. |
| Figure 3 | `F3c` and `F3d` contain thresholds and deployment sweeps. The 11 March 2026 example in `F3a` and monthly components in `F3b` require the utility run. The observed series covers the prefecture. Simulations depict the island grid. |
| Figure 4 | `F4a`, `F4bc`, `municipal_layers` and `city_projections` cover 2025, 2030, 2040 and 2050. Class breaks are 50, 75, 100, 150 and 200 percent. |
| Figure 5 | `S2`, `F5b`, `F5c_blocks`, `F5d` and `F5e` supply group shares, displayed inset percentages, a grouped curve and category totals. Each public curve increment combines at least ten rooftops. Exact inset amounts, early ranks and building maps require a licensed run. |

## Chronological model from original files

First check the providers' conditions. Obtain the 32 files marked `dispatch` or `figure` in `data/official_download_manifest.csv` from Okinawa Electric Power Company (OEPC). With network access and permission to retrieve them, run the following from a clean copy.

~~~sh
node --version
python 00_download_public_data.py
python run_all.py --originals
~~~

The downloader writes to `data_raw/`. `--all` also checks 23 optional public files. `--only FILENAME` requests one listed item. `data_raw/access_log.csv` records URL, UTC time, status, byte count and SHA256. A blank reference digest means no matching original was archived. A failed request does not abort subsequent downloads. New editions with a different digest are kept separately. The analysis requires the archived editions of all 32 files. If necessary, place an authorized unchanged copy under its exact manifest filename. Stop at login, payment, verification or access denial. Do not bypass access restrictions.

The preparation module extracts nine intervals from page 1 of `necessity.pdf`, reconstructs connection shares from the two `situation` workbooks and parses the annual sales page. The latter is saved as `sales_2025.html`. The remaining 28 files supply demand, generation and curtailment. Derived local inputs and half-hourly results are written under `private/regenerated/`. Keep the original names, encodings and layouts.

The parser reads hourly records before February 2024 and half-hourly records thereafter. FY2025 contains 17,520 half-hours. Main available PV equals recorded generation plus recorded curtailment. Alternatives add one more curtailed quantity for the nine listed times or for all 111 affected intervals. The minimum is refitted in each case. Matching annual curtailed energy is a calibration condition. Event overlap is a separate diagnostic. Earlier fitted floors are divided by their own annual peaks and scaled to the FY2025 main grid peak.

Storage starts empty, has 0.90 round-trip efficiency and carries state through the year without a forced year-end reset.

`src/05_hosting_capacity.py` calls `04_supply_demand_balance.py` and the two JavaScript solvers. Model half-hour energies are multiplied by two for Figure 3a in MW. Annual and monthly energy balances retain their native energy units.

### Irradiance and reference documents

The three irradiance files below were prepared for this study from the AMATERASS Himawari product. Obtain the product from the provider under its registration and research terms, and contact the corresponding author for the processing steps. Place all three files in `data_raw/` and keep the original grids and units.

- `Okinawa_SWR_2025FY_Municipalities.csv` has one record per municipality, `Municipality_Code`, `SWR_Jan_Daily` through `SWR_Dec_Daily` in kWh per square metre per day and `SWR_Annual_Mean` in kWh per square metre per year. In source mode this regenerates the municipal irradiation inputs, the monthly Erbs split and annual specific yields. Without it the chronological run uses the archived specific yields and roof totals.
- `Okinawa_SWR_2025FY.tif` is the annual 0.01 degree geographic GeoTIFF, north up, in kWh per square metre. Add this file before running `--originals` for the four station comparisons in S4.
- `Okinawa_SWR_2025FY_100m_Bilinear.tif` is required with `--licensed`. It is a separate projected 100 m grid.

For manual document checks use the public links in the manifest. Store the PDFs in `data_raw/` under their listed names. Read `04.chapter4.r8_2.pdf` p. 121 for grid sales, `initiativedai2jikaiteishiryouhenn.pdf` p. 11 for roof coefficients, `r03_whole.pdf` pp. 101 and 141 for area proxies, and `049_s01_10.pdf` pp. 7 and 18 for the official scenarios. These references document cited parameters. The analysis does not scrape their tables.

### Licensed roof reconstruction

Request the December 2025 Okinawa Zmap-TOWN II edition from ZENRIN through the product page below or your institution. Check the agreement for analytical use. A license alone does not supply the authors' imagery decisions or the research irradiation raster.

1. Under `private/licensed/sheets/`, retain each of the 41 original T47 tile directory names. Use the building polygon shapefile with its original basename or rename all matching components to `building` with the original extensions. Include geometry, projection and attributes. The loader selects layers 82 and 83 and reads only TPOLYCD, ATTRCD, JCODE, LAYERCD, Shape_Area and ATYPE. The Tokyo datum zones are EPSG 30175 through 30177. The code forms private keys from the tile basename, TPOLYCD and ATTRCD separated by colons.
2. Extract `TKY2JGD.par` from the national grid supplied by GSI. Place it directly under `private/licensed/`. The same folder must contain `exclude.csv`, a locally authorized single column of private keys headed `building_id`. Duplicate removal reduces 573,076 raw polygons to 488,958 before review. The published run excluded 166 of 5,307 inspected outlines and retained 318 uncertain outlines. Repeating this judgment independently may produce a different inventory. Neither review list is supplied.
3. Obtain the matching FY2025 AMATERASS annual 100 m bilinear GeoTIFF in EPSG 32652 from the authorized source and place it in `data_raw/` as `Okinawa_SWR_2025FY_100m_Bilinear.tif`. It must retain the original grid origin, pixel values in kWh per square metre per year and pixel registration. The model uses the containing cell at the corrected centroid divided by the provider's annual municipal mean. Also provide the municipal CSV described above. The monthly global values and annual municipal means are distinct inputs.
4. Optional checks use `opendata_7063.zip` from the Okinawa Prefecture open data portal and an authorized `unresolved.csv` with the same private key column. Military land is counted once per contained centroid after geometry repair. Group 0 of the private audit means the prefecture.
5. Use `python run_all.py --licensed --originals --private-maps`, then `python 09_render_reference_maps.py --private`. Omit `--originals` to use archived annual solves. The system writes protected outputs under `private/reconstructed/`. It never replaces distributed inputs. Group thresholds use the published 5% reference solves. This mode checks the original study configuration, not a new policy scenario.

With private maps enabled the local run regenerates capacity and tier layers, all 28 map views and statistical data. The included drawings are reference renderings using the study extents and palette. They do not reproduce slide typography, compositing, or identical map pixels. Treat the renderings as restricted whenever they contain licensed information.

### Independent source checks

Run `python 00_check_optional_sources.py TASK` with one of the following arguments. Keep sales, population and boundary files directly in `data_raw/`. For Naha and Tokyo use `private/licensed/`.

| TASK | Inputs and procedure |
| --- | --- |
| sales | FY2025 6-1-2025.xlsx and 6-2-2025.xlsx. Check columns F and I at the documented source rows. |
| population | Extract JPNSSP1.xlsx through JPNSSP5.xlsx. Use Pop_region_total, with column D as the baseline. |
| boundaries | Supply N03-20250101_47.shp and matching sidecars. Filter the 41 codes, transform to EPSG 6683 and dissolve. |
| naha | Place the 54 building GML files in citygml_bldg. Ten-degree slope and 0.6 share thresholds define the main classification. Shed roofs join gables. |
| tokyo | Provide the authorized intermediate tokyo_per_building_pixelwise.parquet. Use measured rows with positive eligible area and flat shares at least 0.6 or at most 0.2. The original Tokyo point-cloud classification is external. This file is absent from the release and this optional check was not run. |

## Data credit and permissions

The source dates describe editions. The official manifest gives the file URLs for automated retrieval. Manual and licensed sources are listed below. Consult the linked terms and the [Public Data License 1.0](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0) where applicable. All selection, aggregation and modeling are by the authors. No provider endorsement is implied.

| Source | Included material and access to originals | Terms or provider metadata |
| --- | --- | --- |
| [ZENRIN, Zmap-TOWN II, Okinawa, Dec 2025](https://www.zenrin.co.jp/product/category/mapdatabase/zmaptown/index.html) | Only aggregate study results and published chart summaries. Obtain the licensed map and authorized review decisions separately. | [Terms or metadata](https://www.zenrin.co.jp/product/fukusei/index.html) |
| [OEPC, regional demand, output and curtailment, FY2022-25](https://www.okiden.co.jp/business-support/service/supply-and-demand/) | Annual study controls and fitted results only. Retrieve 28 original files using the manifest. | [Terms or metadata](https://www.okiden.co.jp/guideline/) |
| [OEPC, daily control records, March 2026](https://www.okiden.co.jp/business-support/purchase/control/sustainable-data/2025/necessity.pdf) | No operation table or event timestamps. Obtain necessity.pdf from OEPC. | [Terms or metadata](https://www.okiden.co.jp/guideline/) |
| [OEPC, connection status, FY2025](https://www.okiden.co.jp/business-support/purchase/setsuzoku/situation/) | One reported March control and model results only. Retrieve the two workbooks. | [Terms or metadata](https://www.okiden.co.jp/guideline/) |
| [OEPC, demand by sales segment, FY2025](https://www.okiden.co.jp/company/guide/demand/article/2025.html) | No sales composition. Download the source HTML for local parsing. | [Terms or metadata](https://www.okiden.co.jp/guideline/) |
| [ANRE / METI, Electric Power Survey Statistics, FY2025, 6-1 and 6-2](https://www.enecho.meti.go.jp/statistics/electric_power/ep002/results.html) | Processed FY2025 municipal demand, feed-in, voltage shares and row locators. Use the original workbooks for verification. | [Terms or metadata](https://www.enecho.meti.go.jp/about/linksto_thissite/) |
| [Okinawa Prefecture, remote islands, March 2026, p. 121](https://www.pref.okinawa.jp/kensei/tokei/1016451/1038825.html) | Only 11 normalized allocation weights. See the manual checks above. | [Terms or metadata](https://www.pref.okinawa.jp/about/1018114.html) |
| [Okinawa Prefecture, Clean Energy Initiative, appendix](https://www.pref.okinawa.jp/_res/projects/default_project/_page_/001/013/593/initiativedai2jikaiteishiryouhenn.pdf) | Only cited roof factors. Refer to the appendix for original tables. | [Terms or metadata](https://www.pref.okinawa.jp/about/1018114.html) |
| [Okinawa Prefecture, US military land, release 2021-08-03](https://gis.pref.okinawa.jp/OpenData/) | Aggregate study overlap results only. Obtain the open boundary archive for the local land check. | [Terms or metadata](https://www.pref.okinawa.jp/kensei/tokei/1016460/1016461.html) |
| [NIES, Japan SSP municipal population, edition 2, ERTDF 2-1805](https://adaptation-platform.nies.go.jp/data/socioeconomic/file2603/JPNSSP_city.zip) | Municipal totals for five pathways and four years, filtered to Okinawa. Obtain the archive for validation. | [Terms or metadata](https://adaptation-platform.nies.go.jp/about/policy.html) |
| [MLIT, PLATEAU Naha CityGML, FY2020](https://www.geospatial.jp/ckan/dataset/plateau-47201-naha-shi-2020) | Roof form calibration by size. Obtain the GML from the provider. | [Terms or metadata](https://www.mlit.go.jp/report/press/toshi03_hh_000078.html) |
| [MLIT National Land Numerical Information, N03, 2025-01-01](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N03-2025.html) | Municipal boundaries dissolved and projected to EPSG 6683. See the manifest for the source archive. | [Terms or metadata](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N03-2025.html) |
| [AMATERASS / Himawari, FY2025, research supply](https://amaterass.science/ja/product-download/) | Annual modeled PV yield and generation only. Obtain the product from AMATERASS under its research terms. | [Terms or metadata](https://amaterass.science/ja/product-download/) |
| [JMA, station irradiation and 1991-2020 normals](https://www.data.jma.go.jp/stats/etrn/index.php) | Station coordinates, annual measurements and normals for four stations. Use the listed monthly, normal and station records. | [Terms or metadata](https://www.jma.go.jp/jma/kishou/info/coment.html) |
| [Tokyo Metropolitan Government, 23 wards, release 2024-10-31](https://catalog.data.metro.tokyo.lg.jp/dataset/t000029d0000000024) | Aggregate suitability factors only. Obtain point clouds and the authorized classification separately. | [Terms or metadata](https://search.ckan.jp/datasets/catalog.data.metro.tokyo.lg.jp__dataset%3At000029d0000000024) |
| [GSI, nationwide aerial photography](https://maps.gsi.go.jp/development/ichiran.html) | No imagery or review keys. Consult official imagery for authorized visual review. | [Terms or metadata](https://web1.gsi.go.jp/kikakuchousei/kikakuchousei40182.html) |
| [GSI, TKY2JGD national parameters](https://www.gsi.go.jp/sokuchikijun/tky2jgd_download.html) | No parameter file. Obtain the GSI grid and extract it locally. | [Terms or metadata](https://web1.gsi.go.jp/kikakuchousei/kikakuchousei40182.html) |
| [OEPC submission to METI Grid Working Group, item 049, pp. 7 and 18](https://www.meti.go.jp/shingikai/enecho/shoene_shinene/shin_energy/keito_wg/pdf/049_s01_10.pdf) | Only two scenario levels. Consult the official submission for the source tables. | [Terms or metadata](https://www.meti.go.jp/main/rules.html) |
| [Ministry of the Environment, REPOS, FY2021](https://repos.env.go.jp/web/dat/report/r03/r03_whole.pdf) | Only the two proxy area thresholds. Read the FY2021 report for the original definitions. | [Terms or metadata](https://repos.env.go.jp/web/help/question#anchor-3) |

Credit NIES and ERTDF project 2-1805 via the [Japan SSP source page](https://adaptation-platform.nies.go.jp/data/socioeconomic/). For AMATERASS credit the research providers and [Takenaka et al.](https://doi.org/10.1029/2009JD013337) and consult the [related method](https://doi.org/10.3390/rs12152472).

## License and citation

The MIT license covers Python and JavaScript software. The study authors' own inputs, derived results, dictionary and documentation are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) to the extent rights are theirs. All external data and any protected portions of mixed tables remain subject to the terms in the inventory. The licensing of scripts does not extend to commercial maps, the utility archives, the original satellite product, or other third-party resources. See `LICENSE`.

Long, Y., Zhou, Z., Gong, Y., Wang, R., Wang, N. and Yoshida, Y. (2026). *Grid hosting capacity limits rooftop photovoltaic deployment on the islands of Okinawa*. Research software and aggregate data. Available at https://github.com/zhouziyi-sketch/Okinawa_rooftop_PV_hosting_capacity.

Contact Yin Long at longyinutokyo@gmail.com.
