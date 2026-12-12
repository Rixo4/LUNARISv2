"""Stage 01 data tools. Run from the repository root with Python 3.11+."""
import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import stat
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

ARCHIVE = 'bouldering_dataset_2024_YOLO_and_detectron2_format.zip'
URL = 'https://zenodo.org/records/14250874/files/' + ARCHIVE + '?download=1'
MD5 = '9bca6f6ab69a5090b7b5081189191703'
RAW = Path('scientific_data/downloads')
EXTRACTED = Path('scientific_data/extracted/bouldering2024')
MANIFEST = Path('scientific_data/manifests')
GROUP_FIELDS = ['source_id','body','region_group','split','provenance','coverage_review','license_review','metadata_ref','gsd_m_per_px','review_notes']
SPLITS = ('train','val','test')


def digest(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def unpack(archive, target, expected=MD5):
    if digest(archive, 'md5') != expected:
        raise ValueError('Archive checksum does not match publisher MD5.')
    if target.exists():
        raise FileExistsError(f'{target} already exists; do not overwrite an audit input')
    with zipfile.ZipFile(archive) as z:
        seen = set()
        total = 0
        for item in z.infolist():
            name = item.filename
            path = PurePosixPath(name)
            mode = item.external_attr >> 16
            if path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name or not path.parts or stat.S_ISLNK(mode):
                raise ValueError(f'Unsafe archive member: {name}')
            key = str(path).casefold()
            if key in seen:
                raise ValueError(f'Duplicate archive member: {name}')
            seen.add(key)
            total += item.file_size
        target.parent.mkdir(parents=True, exist_ok=True)
        if total > 20 * 1024**3 or total > shutil.disk_usage(target.parent).free:
            raise ValueError('Extraction exceeds safety limit or available disk space.')
        target.mkdir()
        try:
            z.extractall(target)
        except Exception:
            shutil.rmtree(target)
            raise
    print('Checksum verified; extracted to', target)


def download():
    RAW.mkdir(parents=True, exist_ok=True)
    archive = RAW / ARCHIVE
    if not archive.exists():
        part = archive.with_suffix('.part')
        print('Downloading ~601 MB from Zenodo. If unavailable, download manually into', RAW)
        with urllib.request.urlopen(URL, timeout=90) as response, part.open('wb') as f:
            shutil.copyfileobj(response, f, length=1024*1024)
        if digest(part, 'md5') != MD5:
            raise ValueError(f'Checksum mismatch: {part}; remove and retry.')
        part.rename(archive)
    if digest(archive,'md5') != MD5:
        raise ValueError('Existing download failed checksum; replace it.')
    if not EXTRACTED.exists():
        unpack(archive, EXTRACTED)
    else:
        print('Archive verified; using existing extraction (not re-extracted).')


def labels(path):
    from shapely.geometry import Polygon
    if not path.is_file():
        return 0, ['missing_label']
    errors = []
    count = 0
    for n, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
        if not line.strip():
            continue
        p = line.split()
        try:
            if p[0] != '0' or len(p) < 7 or len(p)%2 != 1:
                raise ValueError('expected class 0 and >=3 coordinate pairs')
            xy = list(map(float,p[1:]))
            if not all(math.isfinite(v) and 0<=v<=1 for v in xy):
                raise ValueError('coordinates outside normalized [0,1]')
            poly = Polygon(list(zip(xy[::2],xy[1::2])))
            if not poly.is_valid or poly.area <= 0:
                raise ValueError('invalid or zero-area polygon')
            count += 1
        except (ValueError, IndexError) as e:
            errors.append(f'line {n}: {e}')
    return count, errors


def source_id(stem):
    # Published example: M121118602_00875_image.png. No body is inferred from M prefix.
    m = re.fullmatch(r'(.+?)_\d+_image', stem, re.IGNORECASE)
    return m.group(1) if m else ''


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(rows)


def audit(root, out):
    from PIL import Image
    from PIL import UnidentifiedImageError
    root = root.resolve()
    rows=[]; sources=set(); hashes=defaultdict(list); errors=Counter()
    for img in sorted(root.rglob('*')):
        if not img.is_file() or img.parent.name != 'images' or img.suffix.lower() not in ('.png','.jpg','.jpeg','.tif','.tiff'):
            continue
        label = img.parent.parent/'labels'/(img.stem+'.txt')
        count, issues=labels(label)
        sid=source_id(img.stem)
        if not sid: issues.append('unparsed_source_id')
        width=height=0
        try:
            with Image.open(img) as im:
                width,height=im.size; im.verify()
            with Image.open(img) as im:
                im.load()
        except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
            issues.append('invalid_image')
        rel=img.relative_to(root).as_posix(); h=digest(img)
        hashes[h].append(rel)
        if sid: sources.add(sid)
        errors.update(issues)
        rows.append(dict(image=rel,label=label.relative_to(root).as_posix(),original_split=img.parent.parent.name,source_id=sid,width=width,height=height,instances=count,image_sha256=h,label_sha256=digest(label) if label.is_file() else '',issues='; '.join(issues)))
    if not rows: raise ValueError('No images found in documented images/ folders; inspect the archive README.')
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'tile_audit.csv', list(rows[0]), rows)
    groups=out/'source_review.csv'
    if not groups.exists():
        write_csv(groups,GROUP_FIELDS, [dict(source_id=s) for s in sorted(sources)])
    report=dict(images=len(rows),valid_polygon_instances=sum(r['instances'] for r in rows),source_ids=len(sources),unparsed_source_ids=sum(not r['source_id'] for r in rows),images_with_issues=sum(bool(r['issues']) for r in rows),exact_file_duplicate_groups=[v for v in hashes.values() if len(v)>1],source_ids_across_original_splits={s:sorted({r['original_split'] for r in rows if r['source_id']==s}) for s in sorted(sources) if len({r['original_split'] for r in rows if r['source_id']==s})>1},original_split_counts=dict(Counter(r['original_split'] for r in rows)),issues=dict(errors),lunar_count=None,gate='REVIEW_REQUIRED')
    (out/'audit_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
    print('Review source_review.csv before preparing any training split.')
    return report


def prepare(root, manifests, target):
    # A deliberate manual gate: source IDs do not prove geographic independence.
    with (manifests/'tile_audit.csv').open(newline='',encoding='utf-8') as f: rows=list(csv.DictReader(f))
    with (manifests/'source_review.csv').open(newline='',encoding='utf-8') as f: review=list(csv.DictReader(f))
    groups={r['source_id']:r for r in review}
    if len(groups)!=len(review): raise ValueError('Duplicate source review IDs')
    selected=[]; region_splits={}; hash_splits={}; counts=Counter(); group_sets=defaultdict(set)
    for row in rows:
        r=groups.get(row['source_id'])
        if not r or r['body'] not in ('moon','mars','earth','exclude'):
            raise ValueError(f'Unreviewed source: {row["image"]}')
        if r['body']!='moon': continue
        if row['issues']: raise ValueError(f'Fix or exclude invalid lunar input: {row["image"]}: {row["issues"]}')
        if r['split'] not in SPLITS or not r['region_group'] or not r['metadata_ref'] or not r['review_notes']:
            raise ValueError(f'Missing geographic review: {r["source_id"]}')
        if r['coverage_review']!='complete' or r['license_review']!='approved':
            raise ValueError(f'Coverage/license not approved: {r["source_id"]}')
        if r['provenance'] not in ('manual_reviewed','mixed_reviewed') or (r['split'] in ('val','test') and r['provenance']!='manual_reviewed'):
            raise ValueError(f'Validation/test requires independently reviewed manual labels: {r["source_id"]}')
        try: gsd=float(r['gsd_m_per_px']); assert math.isfinite(gsd) and gsd>0
        except (ValueError, AssertionError): raise ValueError(f'Valid native GSD required: {r["source_id"]}')
        split=r['split']; region=r['region_group']
        if region_splits.setdefault(region,split)!=split: raise ValueError(f'Region leakage: {region}')
        h=row['image_sha256']
        if h in hash_splits: raise ValueError(f'Duplicate image bytes: {row["image"]}; resolve before export')
        hash_splits[h]=split
        for k,hkey in [('image','image_sha256'),('label','label_sha256')]:
            p=(root/row[k]).resolve()
            if not p.is_relative_to(root.resolve()) or digest(p)!=row[hkey]: raise ValueError(f'Input changed since audit: {p}')
        selected.append((row,r)); counts[split]+=1; group_sets[split].add(region)
    if any(not counts[s] for s in SPLITS): raise ValueError('All three splits need approved lunar tiles.')
    if target.exists(): raise FileExistsError('Choose a new versioned output directory.')
    target.mkdir(parents=True)
    try:
        exported=[]
        for i,(row,r) in enumerate(selected):
            split=r['split']; img=root/row['image']; label=root/row['label']; name=f'{i:06d}_{img.stem}'
            ip=target/split/'images'/(name+img.suffix.lower()); lp=target/split/'labels'/(name+'.txt')
            ip.parent.mkdir(parents=True,exist_ok=True); lp.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(img,ip); shutil.copy2(label,lp)
            exported.append({**row,**r,'export_image':ip.relative_to(target).as_posix()})
        # JSON is valid YAML; quote path safely for Windows.
        (target/'data.yaml').write_text(json.dumps({'path':target.resolve().as_posix(),'train':'train/images','val':'val/images','test':'test/images','names':{0:'boulder'}},indent=2),encoding='utf-8')
        write_csv(target/'manifest.csv',list(exported[0]),exported)
        (target/'split_report.json').write_text(json.dumps({'tile_counts':dict(counts),'group_counts':{k:len(v) for k,v in group_sets.items()},'instances_by_split':{s:sum(int(row['instances']) for row,r in selected if r['split']==s) for s in SPLITS},'status':'EXPORTED_PENDING_FINAL_GEOGRAPHIC_AND_LABEL_SIGNOFF'},indent=2),encoding='utf-8')
    except Exception:
        shutil.rmtree(target); raise
    print('Exported candidate training dataset:',target,dict(counts))


def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('download')
    a=sub.add_parser('audit'); a.add_argument('--root',type=Path,default=EXTRACTED); a.add_argument('--out',type=Path,default=MANIFEST)
    b=sub.add_parser('prepare'); b.add_argument('--root',type=Path,default=EXTRACTED); b.add_argument('--manifests',type=Path,default=MANIFEST); b.add_argument('--target',type=Path,default=Path('scientific_data/prepared/lunar_v1'))
    sub.add_parser('prepare-experiments')
    args=p.parse_args()
    if args.cmd=='download': download()
    elif args.cmd=='audit': audit(args.root,args.out)
    elif args.cmd=='prepare': prepare(args.root,args.manifests,args.target)
    else:
        from ml.datasets.stage01c import export_approved_experiments
        print(json.dumps(export_approved_experiments(), indent=2))

if __name__=='__main__': main()
