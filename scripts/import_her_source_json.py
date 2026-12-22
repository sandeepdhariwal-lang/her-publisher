"""Import HER structured source JSON into canonical editorial packages."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path

def _clean(value):
    if value is None: return ""
    if isinstance(value, list): return "; ".join(str(x) for x in value)
    if isinstance(value, dict): return "; ".join(f"{k}: {_clean(v)}" for k,v in value.items())
    return str(value)

def convert_item(item, series_meta, source_label):
    cid=item["id"]
    slides=[]
    claims=[]
    for idx, raw in enumerate(item.get("slides", []), 1):
        role=raw.get("role", f"Slide {idx}")
        headline=raw.get("title") or raw.get("header") or role
        body_parts=[]
        for key in ("subtitle","disclaimer","paragraphs","footer","footer_line_1","footer_line_2","marker_label","marker_coordinates","scale_bar","map_classification","qa_note"):
            if key in raw and raw[key] not in (None,""):
                body_parts.append(f"{key.replace('_',' ').title()}: {_clean(raw[key])}")
        if raw.get("dimensions"): body_parts.append("Dimensions / specifications: "+_clean(raw["dimensions"]))
        if raw.get("key_landmarks"): body_parts.append("Key landmarks: "+_clean(raw["key_landmarks"]))
        if not body_parts:
            body_parts.append("Structured source fields: "+_clean({k:v for k,v in raw.items() if k not in {"slide_number","file","role","header","title"}}))
        claim_id=f"C{idx}"
        claim_text=f"Slide {idx} source content for {item.get('monument',cid)}: "+ " ".join(body_parts)
        claims.append({"claim_id":claim_id,"text":claim_text,"source_ids":["S-INPUT"],"status":"supported"})
        slides.append({
            "slide_number":idx,
            "role":role,
            "headline":headline,
            "body":"\n\n".join(body_parts),
            "claim_ids":[claim_id],
            "source_file_reference":raw.get("file"),
            "asset":None
        })
    period=item.get("period","Period not supplied")
    coords=item.get("coordinates")
    editorial={
        "title":f"{item.get('monument',cid)} — {item.get('classification','HERITAGE')}",
        "central_thesis":f"{item.get('monument',cid)} is presented in the supplied HER source as an example of {item.get('classification','heritage architecture').lower()}.",
        "summary":f"{item.get('monument',cid)}, located in {item.get('location','location not supplied')}, dated {period}. This package transcribes the supplied slide content and retains its production notes."
    }
    data={
        "schema_version":"1.0",
        "content_id":cid,
        "revision":1,
        "pillar":"heritage",
        "editorial":editorial,
        "sources":[{
            "source_id":"S-INPUT",
            "title":source_label,
            "document_ref":f"attached-source-json#items[{cid}]",
            "publisher":"User-provided HER source package",
            "source_type":"user_supplied_structured_content",
            "supports":["Transcription and structuring of the supplied source fields only; no independent factual verification implied."]
        }],
        "claims":claims,
        "slides":slides,
        "source_metadata":{
            "series":series_meta.get("series"),
            "series_title":series_meta.get("series_title"),
            "standard_version":series_meta.get("standard_version"),
            "classification":item.get("classification"),
            "location":item.get("location"),
            "period":period,
            "coordinates":coords,
            "status_in_source":item.get("status"),
            "export_path":item.get("export_path")
        },
        "editorial_notes":{
            "ingestion_mode":"transcription_only",
            "fact_check_status":"not_independently_verified",
            "visual_asset_status":"referenced_files_not_included_in_attached_json",
            "review_required":["Verify factual claims against authoritative sources before content approval.","Supply and inspect referenced slide images before visual approval.","Review dimensions, map labels, scale bars and reconstruction claims where present."]
        }
    }
    return data

def main():
    p=argparse.ArgumentParser()
    p.add_argument("source_json",type=Path)
    p.add_argument("--output-root",type=Path,required=True)
    p.add_argument("--include-status",default="completed")
    p.add_argument("--source-item-id", help="Import one exact source item ID")
    p.add_argument("--content-id", help="Assign a new HER content ID; requires --source-item-id")
    a=p.parse_args()
    if a.content_id and not a.source_item_id:
        p.error("--content-id requires --source-item-id")
    raw=json.loads(a.source_json.read_text(encoding="utf-8"))
    items=raw.get("items",[])
    count=0
    for item in items:
        if a.source_item_id and item.get("id") != a.source_item_id: continue
        if item.get("status") != a.include_status: continue
        source_id=item["id"]
        if a.content_id:
            item=dict(item)
            item["id"]=a.content_id
        data=convert_item(item,raw,a.source_json.name)
        data["source_metadata"]["source_item_id"]=source_id
        out=a.output_root/item["id"]
        out.mkdir(parents=True,exist_ok=True)
        (out/"content.json").write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        (out/"source-record.json").write_text(json.dumps(item,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        count+=1
        print(f"Imported {item['id']}: {len(data['slides'])} slides -> {out}")
    print(f"Imported {count} package(s)")
if __name__=="__main__": main()
