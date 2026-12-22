# HER source JSON importer

Import all completed source records:
```bash
python scripts/import_her_source_json.py /path/to/her-source.json --output-root raw_slides
```

Create a new HER content identity from an existing source record without overwriting it:
```bash
python scripts/import_her_source_json.py /path/to/her-source.json --output-root raw_slides --source-item-id HER-08 --content-id HER-11
```

The importer preserves the original source ID in `source_metadata.source_item_id`, selects completed records by default, and writes `content.json` plus `source-record.json`. Imported content remains draft. Factual claims require verification and referenced images must be inspected before visual approval.
