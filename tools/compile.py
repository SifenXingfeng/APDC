"""Unified entry point for APDC development generators; never run by the game."""
from pathlib import Path
import argparse
import os
import runpy
import sys

ROOT = Path(__file__).resolve().parent.parent
TARGETS = {
    'building-icons': ('building_icons.py', 'Import lossless building strip and factory conversion icons'),
    'optimize-startup-assets': ('optimize_startup_assets.py', 'Stage or install compact Cold War pie, wall models and loading art'),
    'unit-texture-dedup': ('unit_texture_dedup.py', 'Share byte-identical unit DDS files and validate mesh bindings'),
    'daily-simulation': ('daily_simulation.py', 'Reuse unchanged parliament support and economy state rollups'),
    'regional-weekly': ('regional_weekly.py', 'Update affected isolation walls and compute reconstruction once per weekly settlement'),
    'map-model-refresh': ('map_model_refresh.py', 'Spread cached pollution cloud and isolation wall restoration over seven days'),
    'pollution-cap': ('pollution_cap.py', 'Install/check opening caps and cached weekly pollution settlement'),
    'pollution-red-gradient': ('pollution_red_gradient.py', 'Recalculate and validate the opening red band across land and sea'),
    'purification-tower': ('purification_tower.py', 'Install independent purification towers, live forecasts and retire the obsolete hospital'),
    'shared-buildings': ('shared_buildings.py', 'Install or check shared-slot buildings, native assets and placement'),
    'city-block-models': ('city_block_models.py', 'Build 25 editable decorative city blocks and optional Blender previews'),
    'city-sprawl': ('city_sprawl.py', 'Build and verify calibrated modern city coverage and native 2060 city art'),
    'government-roof-flags': ('government_roof_flags.py', 'Rebuild the animated government roof flag bindings from the current country flags'),
    'opening-buildings': ('economy/opening_buildings.py', 'Assign and audit the 2060 opening building stock'),
    'isolation-wall-province-icon': ('isolation_wall_province_icon.py', 'Maintain native wall province icons, shared titles and delayed tier effects'),
    'isolation-wall-lakes': ('isolation_wall_lakes.py', 'Route wall pillars and province modifiers to land shores across connected lakes'),
    'isolation-wall-size': ('isolation_wall_size.py', 'Maintain half-size pillars and wall pieces with unchanged terrain seams and gameplay'),
    'isolation-wall-province': ('isolation_wall_province.py', 'Maintain province-only combat modifiers using the exact isolation-wall pillar flags'),
    'isolation-wall-preview': ('isolation_wall_preview.py', 'Make weekly pollution forecasts and source tooltips follow native wall completion immediately'),
    'purification-tower-model': ('purification_tower_model.py', 'Build editable CG-based purification-tower art and studio previews; never installs game content'),
    'isolation-wall-joints': ('isolation_wall_joints.py', 'Join wall segments through shared endpoint heights, canceling independent native center re-grounding'),
    'isolation-wall': ('isolation_wall.py', 'Install/check independent isolation walls, incoming diffusion reduction and coastal/land models'),
    'isolation-wall-qa': ('isolation_wall_qa.py', 'Check native wall placement and prepare isolated diffusion fixtures'),
    'isolation-wall-frontier': ('isolation_wall_frontier.py', 'Maintain continuous pollution-contact wall connections and verify genuine rings'),
    'isolation-wall-grounding': ('isolation_wall_grounding.py', 'Keep wall roots on native terrain and clipped-tail anchors within their visible segments'),
    'isolation-wall-facing': ('isolation_wall_facing.py', 'Face numbered wall surfaces toward the higher-pollution side while preserving grounding and endpoints'),
    'isolation-wall-model': ('isolation_wall_model.py', 'Build editable CG-based pillar/wall art and multi-angle renders; never installs game content'),
    'pollution-clouds': ('pollution_clouds.py', 'Build animated state clouds with outward edge feather and whole-percent opacity'),
    'pollution-cloud-atlas': ('pollution_cloud_atlas.py', 'Pack existing state masks into shared DDS textures and validate native mesh references'),
    'pollution-cloud-model': ('pollution_cloud_model.py', 'Build the full-density editable pollution-cloud art source and white-background animation; no game install'),
    'pollution-cloud-probe': ('pollution_cloud_probe.py', 'Private cloud/flash/opacity-preset/removal feasibility probe; no production installation'),
    'state-decisions': ('state_decisions.py', 'Build the independent state-decision runtime and native-art drawer'),
    'state-decisions-qa': ('state_decisions_qa.py', 'Check or prepare/read isolated state decision lifecycle tests'),
    'state-bop-probe': ('state_bop_probe.py', 'Prepare isolated native balance-of-power decision-list binding tests'),
    'internal-conditions': ('internal_conditions.py', 'Hide internal isolation predicates across all player-facing conditions'),
    'reconstruction': ('reconstruction.py', 'Install state reconstruction, cap, repair, hidden effects and archived artwork'),
    'reconstruction-qa': ('reconstruction_qa.py', 'Check reconstruction preservation and prepare or verify isolated native tests'),
    'sea-diffusion': ('sea_diffusion.py', 'Maintain internal sea/land diffusion and approved header; no sea UI or modifiers'),
    'sea-diffusion-qa': ('sea_diffusion_qa.py', 'Prepare/verify coupled native sea diffusion and independent saved-world calculation'),
    'sea-pollution': ('sea_pollution.py', 'Maintain sea pollution and prepare private interface probes; never launches the game'),
    'naval-region-assets': ('export_naval_region_assets.py', 'Export effective naval-region panel artwork as verified PNGs; no game changes'),
    'map-tooltips': ('map_tooltips.py', 'Maintain cooperation/pollution map hover text; prepare/read private localisation QA'),
    'population-qa': ('population_qa.py', 'Prepare/read private zero-state-population checks; never launches the game'),
    'opening-population': ('opening_population.py', 'Plan or install the real-world 2060 opening population allocation'),
    'opening-population-migration': ('opening_population_migration.py', 'Project monthly migration from a verified opening checkpoint'),
    'population-density': ('population_density.py', 'Build or verify population density artwork, panel and native modifiers'),
    'pollution': ('pollution.py', 'Maintain the native pollution system, labelled 2060 distribution and state-panel UI'),
    'pollution-qa': ('pollution_qa.py', 'Prepare or read private native pollution cases; never launches the game'),
    'country-isolation': ('country_isolation.py', 'Install/check ZZZ isolation; preserve scripted territorial transfers'),
    'state-panel': ('state_panel.py', 'Maintain approved complete-strip state-panel art and 48-slot layout'),
    'state-icons': ('state_icons.py', 'Import or verify approved state-panel status, category and specialization icons'),
    'state-category-modifiers': ('state_category_modifiers.py', 'Compile or verify hidden native state-category modifiers'),
    'state-development-slots': ('state_development_slots.py', 'Maintain starting shared building slots, development caps and the state category tooltip'),
    'state-upgrades': ('state_upgrades.py', 'Maintain regional development paths, native factory reservations, upgrade timers and UI'),
    'state-upgrades-qa': ('state_upgrades_qa.py', 'Prepare or verify isolated regional development engine cases'),
    'state-specialization': ('state_specialization.py', 'Maintain regional specialization rules and the law drawer'),
    'state-panel-assets': ('export_state_panel_assets.py', 'Export effective state/province panel artwork as lossless PNGs; no game changes'),
    'strategic-regions': ('strategic_regions.py', 'Audit strategic-region connectivity against current province pixels and whole states'),
    'map-finish': ('map_maintenance/finish_geography.py', 'Plan or apply the Cold War, pollution and reconstruction adaptations after state boundary edits'),
    'cooperation-map-palette': ('cooperation_map_palette.py', 'Check or regenerate country colors for the cooperation map mode'),
    'head-of-state-ui': ('head_of_state_ui.py', 'Maintain head-of-state portraits/names and remove unrequested subtype panels; default check'),
    'political-save-check': ('audit_political_save.py', 'Verify actual political and territorial state from a text autosave'),
    'political-setup-qa': ('qa_political_setup.py', 'Prepare/audit a private political QA profile; never launches the game'),
    'political-setup-check': ('check_political_setup.py', 'Read-only document/art/political-data and preservation audit'),
    'political-setup': ('import_political_setup.py', 'Import approved 2060 political documents/art; default read-only plan'),
    'native-content-check': ('check_native_content.py', 'Validate independent native candidates/actions/rules; no generation'),
    'native-content-qa': ('native_content_qa.py', 'Prepare or verify private native-content tests; does not launch the game'),
    'parliament': ('parliament/build.py', 'Maintain shared parliament rules/UI/art; preserve native content'),
    'parliament-check': ('parliament/verify.py', 'Check parliament scripts and numerical rules'),
    'parliament-ui-check': ('parliament/verify_ui_corrections.py', 'Check parliament UI bindings'),
    'parliament-bills-check': ('parliament/check_special_bills.py', 'Check native special-bill files without generating anything'),
    'parliament-bills-qa': ('parliament/special_bills_qa.py', 'Prepare or verify a private native-bill test; does not launch the game'),
    'cold-war': ('cold_war/build.py', 'Maintain Cold War view/UI; preserve native content; --map rebuilds geography'),
    'economy': ('economy/build_all.py', 'Rebuild economy; check original-document inputs first'),
    'economy-backend': ('economy/build_backend.py', 'Rebuild the economy backend'),
    'economy-equipment': ('economy/build_equipment.py', 'Rebuild the private-equipment catalogue'),
    'economy-ui': ('economy/build_ui.py', 'Rebuild the economy interface'),
    'economy-market': ('economy/build_market.py', 'Rebuild the consumer-goods market'),
    'economy-law-display': ('economy/build_law_stat_display.py', 'Rebuild law modifier presentation'),
    'native-law-art': ('economy/native_law_art.py', 'Check or import native economy/trade/conscription icons and retire unprovided options'),
    'native-laws': ('economy/native_laws.py', 'Check or maintain approved native law conditions, automatic demotion and summaries'),
    'native-laws-qa': ('economy/native_laws_qa.py', 'Prepare or verify isolated native-law engine cases; never launches'),
    'resource-blockade': ('economy/resource_blockade.py', 'Check or prepare/verify isolated resource-blockade lifecycle tests; never launches'),
    'economy-law-tooltips': ('economy/law_presentation.py', 'Update neutral trade/output rates and native-style law cost tooltips; no design import'),
    'economy-law-tooltip-qa': ('economy/law_tooltip_qa.py', 'Prepare or verify isolated law tooltip resolution checks; never launches'),
    'economy-native-consumer-qa': ('economy/native_consumer_qa.py', 'Prepare an isolated vanilla-engine consumer-goods rounding probe; never launches the game'),
    'economy-native-allocation-qa': ('economy/native_allocation_qa.py', 'Prepare native-engine checks of the actual compiled APDC consumer allocation API; never launches'),
    'loading-images': ('loading_screens/import_images.py', 'Import the selected loading-screen artwork'),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='list available generators without running them')
    parser.add_argument('target', nargs='?', choices=TARGETS)
    parser.add_argument('arguments', nargs=argparse.REMAINDER, help='arguments forwarded to the selected generator')
    args = parser.parse_args(argv)
    if args.list or args.target is None:
        for name, (entry, description) in TARGETS.items():
            print(f'{name:24} {description}\n{"":24} tools/{entry}')
        return 0
    relative, description = TARGETS[args.target]
    if any(value in ('-h', '--help') for value in args.arguments):
        print(f'{args.target}: {description}\nImplementation: tools/{relative}\nSee tools/README.md and the subsystem maintenance notes.')
        return 0
    entry = ROOT / 'tools' / relative
    if not entry.is_file():
        parser.error(f'generator is missing: {entry}')
    arguments = args.arguments[1:] if args.arguments[:1] == ['--'] else args.arguments
    os.chdir(ROOT)
    sys.path.insert(0, str(entry.parent))
    sys.argv = [str(entry), *arguments]
    try:
        runpy.run_path(str(entry), run_name='__main__')
    except SystemExit as exc:
        if exc.code not in (None, 0):
            raise
    # Generated shared systems must retain the installed country boundary.
    if (args.target in {'parliament', 'cold-war', 'economy', 'economy-backend',
                       'economy-equipment', 'economy-ui', 'economy-market'} or
        args.target in {'political-setup','native-laws','native-law-art'} and '--apply' in arguments) and (
            ROOT / 'common/scripted_triggers/APDC_isolation.txt').exists():
        sys.argv = [str(ROOT / 'tools/country_isolation.py'), '--apply']
        runpy.run_path(str(ROOT / 'tools/country_isolation.py'), run_name='__main__')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
