"""All package locations are relative to this file. No network access in the offline run."""
from pathlib import Path
ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
CODE = ROOT / 'src'
OUT = ROOT / 'results'
PRIVATE = ROOT / 'private'
RAW = ROOT / 'data_raw'
UTILITY = RAW
LICENSED = PRIVATE / 'licensed'
REPLAY = PRIVATE / 'regenerated'
START = 2025
INTERVAL = 0.5
def inputs():
    return dict(regional=UTILITY, old_dir=UTILITY, first_half_hour='2024-02',
                fiscal_start_month=4, fy_start=2022, last_month='2026-03',
                timezone='Asia/Tokyo', encoding='cp932', solve_tol_MW=1.e-8,
                eta=0.90, step_MW=25)


STOCK = PRIVATE / 'reconstructed'
SHEETS = LICENSED / 'sheets'
GRID = LICENSED / 'TKY2JGD.par'
EXCLUSIONS = LICENSED / 'exclude.csv'
RASTER = RAW / 'Okinawa_SWR_2025FY_100m_Bilinear.tif'
REBUILT = set()

NEW = {}
VALUES = {}
TABLES = {'boundaries': 'okinawa_municipal_boundaries_epsg6683', 'solar_latitudes': 'municipal_solar_reference_latitudes', 'roof_parameters': 'naha_roof_fractions_and_tokyo_suitability', 'source_rows': 'meti_statistical_workbook_rows', 'ssp_population': 'municipal_population_by_pathway_and_year', 'municipal_controls': 'municipal_demand_and_pv_feed_in', 'annual_structure': 'annual_demand_shares_by_voltage', 'monthly_structure': 'monthly_demand_shares_by_voltage', 'station_observations': 'jma_station_irradiation_and_normals', 'specific_yield': 'annual_pv_yield_by_municipality_and_roof_form', 'rooftop_totals': 'rooftop_capacity_by_grid', 'town_roofs': 'rooftop_capacity_by_municipality', 'calibration': 'fitted_floors_and_event_overlap', 'floor_history': 'fitted_minimum_generation_by_year', 'threshold_runs': 'hosting_capacity_okinawa_island', 'deployment_runs': 'pv_use_and_curtailment_by_installed_fraction', 'existing_runs': 'hosting_and_additional_capacity_with_existing_pv', 'fixed_runs': 'annual_model_energy_at_fixed_capacity', 'footprint_groups': 'prefecture_capacity_by_footprint_threshold', 'tilt_runs': 'prefecture_capacity_by_flat_roof_tilt', 'tier_audit': 'island_rooftop_groups_and_land_review', 'municipal_tiers': 'municipal_capacity_by_hosting_group', 'type_tiers': 'island_pv_capacity_by_building_type_and_group', 'rank_blocks': 'island_cumulative_capacity_curve_blocks', 'island_counts': 'remote_grid_capacity_distribution', 'island_density': 'remote_grid_smoothed_capacity_curves', 'card_counts': 'municipal_card_capacity_histograms', 'window_tiers': 'figure5_inset_chart_percentages', 'windows': 'figure5_inset_projected_bounds', 'views': 'map_extents_and_image_dimensions'}
MODULES = {'tables_io': '00_table_io', 'prepare': '00_prepare_original_files', 'calibration': '01_roof_calibration', 'geometries': '01_deduplicate_buildings', 'datum': '01_correct_datum', 'licensed': '01_rooftop_capacity', 'audit_land': '01_land_use_review', 'solar': '02_solar_geometry', 'generation': '02_generation', 'allocation': '03_demand_allocation', 'dispatch': '04_supply_demand_balance', 'chronology': '05_hosting_capacity', 'population': '06_population_scenarios', 'groups': '07_rooftop_groups', 'balance': '08_tables_and_figure_data', 'maps': '09_municipal_map_layers'}
def modules(names):
    import sys,importlib.util
    for key in names.split():
        if key in sys.modules and getattr(sys.modules[key],'__file__',None)==str(CODE/(MODULES[key]+'.py')):continue
        spec=importlib.util.spec_from_file_location(key,CODE/(MODULES[key]+'.py'))
        mod=importlib.util.module_from_spec(spec)
        sys.modules[key]=mod
        spec.loader.exec_module(mod)
