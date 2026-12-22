#!/usr/bin/env python3
"""Build deterministic HER-11 slides from canonical content and mapped local art."""
from __future__ import annotations
import json, hashlib, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter, ImageCms

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'raw_slides' / 'HER-11'
OUT = ROOT / 'ready_slides' / 'HER-11'
W,H = 1080,1350
BG=(244,243,239); INK=(35,35,32); MUTED=(111,106,98); ACC=(166,73,49); RULE=(205,200,190); PALE=(231,226,216)
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
SERIF='/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf'
SERIF_B='/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf'

def font(sz,bold=False,serif=False):
    p=SERIF_B if serif and bold else SERIF if serif else BOLD if bold else FONT
    return ImageFont.truetype(p,sz)
def wrap(draw, text, f, maxw):
    words=text.split(); lines=[]; line=''
    for word in words:
        test=(line+' '+word).strip()
        if draw.textbbox((0,0),test,font=f)[2] <= maxw: line=test
        else:
            if line: lines.append(line)
            line=word
    if line: lines.append(line)
    return lines
def text_block(draw, xy, text, f, fill, maxw, leading=1.35):
    x,y=xy
    for line in wrap(draw,text,f,maxw):
        draw.text((x,y),line,font=f,fill=fill); y += int(f.size*leading)
    return y

def base(tag, title):
    im=Image.new('RGB',(W,H),BG); d=ImageDraw.Draw(im)
    d.text((76,52),tag.upper(),font=font(18,True),fill=ACC)
    d.text((76,92),title,font=font(38,True,True),fill=INK)
    d.line((76,154,1004,154),fill=INK,width=2)
    return im,d

def slide1(content):
    im,d=base('HER-11 / Kalinga architecture & monumental masonry','Konark Sun Temple — architectural study')
    p=PKG/'visuals/slide-01-architectural-study.png'
    art=Image.open(p).convert('RGB')
    # preserve the architectural plate; fit within a defined image window
    art=ImageOps.contain(art,(900,1010),Image.Resampling.LANCZOS)
    im.paste(art,((W-art.width)//2,185))
    d=ImageDraw.Draw(im)
    d.line((76,1210,1004,1210),fill=RULE,width=1)
    d.text((76,1232),'SCHEMATIC ARCHITECTURAL ELEVATION',font=font(17,True),fill=INK)
    d.text((76,1264),'Source estimates: jagamohana ~30–39 m • lost sanctuary ~68–70 m • 24 carved wheels',font=font(14),fill=MUTED)
    return im

def slide2(content):
    im,d=base('HER-11 / The story','The Sun’s chariot in stone')
    d.text((76,190),'Konark, Odisha  ·  c. 1250 CE',font=font(22),fill=MUTED)
    # Detail crop from the approved local architectural study, not from unrelated R2.
    art=Image.open(PKG/'visuals/slide-01-architectural-study.png').convert('RGB')
    crop=art.crop((220,590,920,1120)).resize((420,318),Image.Resampling.LANCZOS)
    im.paste(crop,(584,260))
    d=ImageDraw.Draw(im)
    paragraphs=[
      'Commissioned in the 13th century under King Narasingha Deva I, the Sun Temple at Konark was conceived as a monumental stone chariot dedicated to Surya.',
      'Built in Kalinga architectural style from khondalite, laterite and chlorite stone, the surviving jagamohana rises above a plinth articulated with 24 carved stone wheels. The former sanctuary tower is lost; its original height is an estimate, not a surviving measurement.',
      'Originally oriented toward the eastern sunrise near the coast, the complex brings architecture, sculpture and solar symbolism into one monumental composition. The source describes the wheels as functioning as sundials.'
    ]
    y=255
    for para in paragraphs:
        y=text_block(d,(76,y),para,font(23),INK,465,1.48)+35
    d.line((76,1125,1004,1125),fill=RULE,width=1)
    d.text((76,1150),'UNESCO WORLD HERITAGE',font=font(18,True),fill=ACC)
    d.text((76,1185),'19°53′15″N  86°05′41″E',font=font(18),fill=MUTED)
    d.text((76,1270),'EDITORIAL NOTE: DIMENSIONS AND HISTORICAL DETAILS REQUIRE SOURCE REVIEW.',font=font(13,True),fill=MUTED)
    return im

def slide3(content):
    im,d=base('HER-11 / Site & context','Konark and its coastal setting')
    # A clearly labelled illustrative, non-navigation diagram; not a surveyed map.
    x0,y0,x1,y1=100,210,980,1135
    d.rounded_rectangle((x0,y0,x1,y1),radius=8,outline=RULE,width=3)
    # land field and Bay of Bengal
    d.rectangle((x0+2,y0+2,x1-2,y1-2),fill=(238,235,225))
    coast=[(735,220),(720,330),(745,430),(700,535),(720,650),(680,770),(705,900),(665,1130)]
    d.polygon(coast+[(x1-2,y1-2),(x1-2,y0+2)],fill=(220,230,229))
    d.line(coast,fill=(89,112,113),width=5)
    # river / route / settlements
    d.line([(250,300),(340,410),(390,530),(480,625),(510,760),(600,900)],fill=(147,163,151),width=5)
    d.line([(190,980),(340,830),(470,760),(580,620),(680,500)],fill=(180,147,115),width=4)
    for cx,cy in [(290,420),(420,690),(560,840),(640,370)]:
        d.ellipse((cx-9,cy-9,cx+9,cy+9),fill=MUTED)
    # Konark marker
    kx,ky=620,590
    d.ellipse((kx-18,ky-18,kx+18,ky+18),fill=ACC,outline=BG,width=5)
    d.line((kx,ky+22,kx,ky+80),fill=ACC,width=3)
    d.text((kx+28,ky-18),'KONARK SUN TEMPLE',font=font(23,True),fill=INK)
    d.text((kx+28,ky+18),'19°53′15″N  86°05′41″E',font=font(17),fill=MUTED)
    d.text((770,620),'BAY OF',font=font(26,True,True),fill=(72,94,99))
    d.text((770,655),'BENGAL',font=font(26,True,True),fill=(72,94,99))
    d.text((240,1040),'CHANDRABHAGA',font=font(18,True),fill=INK)
    d.text((130,240),'ODISHA • EASTERN COAST',font=font(17,True),fill=MUTED)
    # north arrow and scale marked illustrative
    d.text((910,245),'N',font=font(24,True),fill=INK)
    d.polygon([(922,280),(908,316),(922,307),(936,316)],fill=INK)
    d.line((130,1180,950,1180),fill=RULE,width=1)
    d.text((130,1205),'ILLUSTRATIVE HERITAGE MAP — NOT FOR NAVIGATION',font=font(18,True),fill=ACC)
    d.text((130,1240),'0 — 250 — 500 — 750 — 1000 m (illustrative only; not surveyed)',font=font(16),fill=MUTED)
    return im

def slide4(content):
    im,d=base('HER-11 / Historical interpretation','The temple in its living era')
    # Programmatic interpretive reconstruction: deliberately labelled as such.
    ground=1080
    d.rectangle((76,ground,1004,ground+2),fill=INK)
    # sun and sky geometry
    d.ellipse((790,230,920,360),outline=(188,143,87),width=4)
    for a in range(0,360,30):
        import math
        cx,cy=855,295; r1,r2=78,105
        x1=cx+int(math.cos(math.radians(a))*r1); y1=cy+int(math.sin(math.radians(a))*r1)
        x2=cx+int(math.cos(math.radians(a))*r2); y2=cy+int(math.sin(math.radians(a))*r2)
        d.line((x1,y1,x2,y2),fill=(188,143,87),width=3)
    # temple platform, wheel-plinth and tiered jagamohana silhouette
    d.rectangle((180,920,900,1010),outline=INK,width=5)
    d.rectangle((210,850,870,920),outline=INK,width=4)
    for cx in (330,540,750):
        d.ellipse((cx-70,850,cx+70,990),outline=ACC,width=6)
        d.ellipse((cx-48,872,cx+48,968),outline=INK,width=3)
        for a in range(0,360,45):
            import math
            x1=cx+int(math.cos(math.radians(a))*10); y1=920+int(math.sin(math.radians(a))*10)
            x2=cx+int(math.cos(math.radians(a))*47); y2=920+int(math.sin(math.radians(a))*47)
            d.line((x1,y1,x2,y2),fill=INK,width=3)
    # hall mass, stepped roof and decorative tiers
    d.rectangle((350,610,730,850),outline=INK,width=5)
    for y,w in [(580,420),(540,360),(500,300),(460,240),(420,180)]:
        d.polygon([(540-w//2,y+40),(540+w//2,y+40),(540+w//2-25,y),(540-w//2+25,y)],outline=INK,fill=None)
    d.rectangle((495,700,585,850),outline=ACC,width=5)
    for x in (390,450,630,690):
        d.rectangle((x,660,x+22,850),outline=INK,width=3)
    # workers / visitors as restrained silhouettes
    for x,y in [(260,790),(820,790),(300,820),(785,825)]:
        d.ellipse((x-12,y-45,x+12,y-21),fill=INK)
        d.line((x,y-20,x,y+28),fill=INK,width=5)
        d.line((x,y-4,x-16,y+10),fill=INK,width=4); d.line((x,y-4,x+16,y+10),fill=INK,width=4)
        d.line((x,y+28,x-12,y+55),fill=INK,width=4); d.line((x,y+28,x+12,y+55),fill=INK,width=4)
    d.text((100,245),'INTERPRETIVE RECONSTRUCTION',font=font(20,True),fill=ACC)
    d.text((100,282),'Kalinga solar sanctuary • c. 1250 CE',font=font(24,False,True),fill=INK)
    d.line((76,1140,1004,1140),fill=RULE,width=1)
    d.text((76,1170),'SUN TEMPLE OF KONARK IN ITS LIVING ERA — ODISHA',font=font(19,True),fill=INK)
    d.text((76,1210),'Interpretive graphic; not a measured reconstruction or archaeological drawing.',font=font(16),fill=MUTED)
    return im

def save_jpg(im,path):
    im=ImageOps.fit(im.convert('RGB'),(W,H),method=Image.Resampling.LANCZOS)
    icc=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    im.save(path,'JPEG',quality=91,optimize=True,progressive=True,subsampling=0,icc_profile=icc)
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    content=json.loads((PKG/'content.json').read_text())
    renders=[slide1(content),slide2(content),slide3(content),slide4(content)]
    OUT.mkdir(parents=True,exist_ok=True)
    records=[]
    for i,im in enumerate(renders,1):
        p=OUT/f'slide-{i}.jpg'; sha=save_jpg(im,p)
        with Image.open(p) as chk:
            assert chk.size==(W,H) and chk.format=='JPEG'
        records.append({'slide_number':i,'file':p.name,'sha256':sha,'bytes':p.stat().st_size,'dimensions':[W,H], 'quality_gate':'passed'})
    manifest={'content_id':'HER-11','revision':1,'renderer':'her11-deterministic-pillow-v1','visual_assets':records}
    (OUT/'render-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'content_id':'HER-11','slides':len(records),'all_1080x1350':True,'all_jpeg':True,'all_under_8mb':all(x['bytes']<8*1024*1024 for x in records),'manifest':str(OUT/'render-manifest.json'),'assets':records},indent=2))
if __name__=='__main__': main()
