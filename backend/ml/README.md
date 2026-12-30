# Detection model

`app/services/detection_model.npz` is trained from scratch by `train_detection.py`.

## Train it again

1. Get `HI-Small_Trans.csv` (476 MB) from [IBM's synthetic laundering dataset](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml). The data is under CDLA-Sharing-1.0; don't commit it here.
2. From `backend/`:

```bash
venv/bin/pip install pandas
venv/bin/python -m ml.train_detection /path/to/HI-Small_Trans.csv
```

The script tests the new model on accounts and days it never saw, compares it with the fixed rules, and writes `ml/report.json`.
