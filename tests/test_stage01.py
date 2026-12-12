import csv
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from PIL import Image
from ml.datasets import stage01 as s

class DataTests(unittest.TestCase):
    def test_safe_unpack(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); z=p/'data.zip'
            with zipfile.ZipFile(z,'w') as f: f.writestr('data/readme.txt','test')
            s.unpack(z,p/'out',s.digest(z,'md5'))
            self.assertEqual((p/'out/data/readme.txt').read_text(),'test')
            with self.assertRaises(ValueError): s.unpack(z,p/'other','wrong')
            with zipfile.ZipFile(z,'w') as f: f.writestr('../escape.txt','test')
            with self.assertRaises(ValueError): s.unpack(z,p/'bad',s.digest(z,'md5'))
    def test_polygon(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'label.txt'; p.write_text('0 0.1 0.1 0.5 0.1 0.5 0.5\n0 0 0 1 1 1 0 0 1\n')
            count,issues=s.labels(p)
            self.assertEqual(count,1); self.assertEqual(len(issues),1)
    def test_audit_and_export_with_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); root=p/'data'; out=p/'audit'
            for i,split in enumerate(('train','validation','test')):
                for folder in ('images','labels'): (root/split/folder).mkdir(parents=True)
                name=f'M{i+123456789}_00001_image'
                Image.new('L',(16,16),i*40).save(root/split/'images'/f'{name}.png')
                (root/split/'labels'/f'{name}.txt').write_text('0 .1 .1 .5 .1 .5 .5\n')
            report=s.audit(root,out); self.assertEqual(report['images'],3); self.assertIsNone(report['lunar_count'])
            with self.assertRaises(ValueError): s.prepare(root,out,p/'prepared')
            with (out/'source_review.csv').open() as f: rows=list(csv.DictReader(f))
            for i,row in enumerate(rows): row.update(body='moon',region_group=f'fixture-{i}',split=s.SPLITS[i],provenance='manual_reviewed',coverage_review='complete',license_review='approved',metadata_ref='synthetic fixture only',gsd_m_per_px='0.6',review_notes='fixture only')
            rows[1]['region_group']=rows[0]['region_group']; s.write_csv(out/'source_review.csv',s.GROUP_FIELDS,rows)
            with self.assertRaisesRegex(ValueError,'Region leakage'): s.prepare(root,out,p/'prepared')
            rows[1]['region_group']='fixture-1'; s.write_csv(out/'source_review.csv',s.GROUP_FIELDS,rows)
            s.prepare(root,out,p/'prepared'); self.assertTrue((p/'prepared/data.yaml').exists())
            self.assertEqual(len(list((p/'prepared').rglob('*.png'))),3)

if __name__=='__main__': unittest.main()
