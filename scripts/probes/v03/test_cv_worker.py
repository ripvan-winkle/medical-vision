"""CPU-only tests with random synthetic weights and generated image."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
from PIL import Image
from cv_worker import Model, ENGLISH_LABELS, run_cv


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SyntheticCVTest(unittest.TestCase):
    def test_cpu_validates_inputs_and_preserves_five_finite_scores(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); image=root/'fake.png'; weights=root/'fake.pt'; manifest=root/'manifest.json'
            Image.new('RGB',(32,24),'gray').save(image)
            meta={'architecture_id':'five_label_cnn_v2','input_shape':[1,224,224],'labels':ENGLISH_LABELS}
            torch.save({'format_version':1,'state_dict':Model().state_dict(),'metadata':meta},weights)
            data={**meta,'weights_sha256':digest(weights),'preprocessing_config':{'mode':'grayscale','normalization':'divide-by-255','resize_to':[224,224]}}
            manifest.write_text(json.dumps(data))
            args=(manifest,weights,image,digest(manifest),digest(weights),digest(image))
            out=run_cv(*args)
            self.assertEqual(len(out['scores']),5)
            self.assertTrue(all(0 <= v <= 1 for v in out['scores']))
            with patch('torch.load',side_effect=AssertionError('must not load')):
                with self.assertRaises(ValueError):run_cv(manifest,weights,image,'0'*64,digest(weights),digest(image))
                with self.assertRaises(ValueError):run_cv(manifest,weights,image,digest(manifest),digest(weights),'0'*64)
                # Even after the application prepared the input, a changed file
                # must not be accepted under the record's original digest.
                original_sha = digest(image)
                Image.new('RGB',(32,24),'red').save(image)
                with self.assertRaises(ValueError):run_cv(manifest,weights,image,digest(manifest),digest(weights),original_sha)
            data['labels']=list(reversed(ENGLISH_LABELS));manifest.write_text(json.dumps(data))
            with self.assertRaises(ValueError):run_cv(manifest,weights,image,digest(manifest),digest(weights),digest(image))


if __name__=='__main__':unittest.main()
