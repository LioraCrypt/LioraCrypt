import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from features import FEATURES, build_features, make_target, prepare
from main import app
from predict import METADATA, MODEL, predict
from bigquery_client import save_prediction

DEMO = Path(__file__).resolve().parents[1] / "demo/btceur_400j.csv"
RAW = pd.read_csv(DEMO)
NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
# Même historique de test, décalé dans le temps pour simuler des données fraîches.
FRESH = RAW.copy()
FRESH["trade_date"] = (pd.to_datetime(FRESH["trade_date"]) + pd.Timedelta(days=7)).dt.strftime("%Y-%m-%d")


def predict_at_fixed_time(raw, demo=False):
    return predict(raw, now=NOW, demo=demo)


class MVPTests(unittest.TestCase):
    def test_feature_order_and_no_future(self):
        df = prepare(RAW)
        X = build_features(df)
        self.assertEqual(list(X.columns), FEATURES)
        self.assertEqual(list(MODEL.feature_names_in_), FEATURES)
        pd.testing.assert_frame_equal(X.iloc[:-10], build_features(df.iloc[:-10]))
        self.assertTrue(pd.isna(make_target(df).iloc[-1]))

    def test_short_window_same_prediction(self):
        full = predict(RAW, now=NOW, demo=True)
        short = predict(RAW.tail(60), now=NOW, demo=True)
        self.assertEqual(full["signal"], short["signal"])
        self.assertEqual(full["probabilities"], short["probabilities"])
        self.assertAlmostEqual(sum(full["probabilities"].values()), 1)

    def test_original_demo(self):
        result = predict(RAW, now=NOW, demo=True)
        self.assertEqual(result["target_date"], "2026-12-03")
        self.assertEqual(result["signal"], "vente")
        self.assertTrue(result["is_stale"])
        self.assertEqual(result["model_version"], "btceur-852987a6a531")

    def test_stale_rejected(self):
        with self.assertRaisesRegex(ValueError, "non a jour"):
            predict(RAW, now=NOW)

    def test_gap_duplicate_or_invalid_price(self):
        with self.assertRaises(ValueError):
            prepare(RAW.drop(index=100))
        with self.assertRaises(ValueError):
            prepare(pd.concat([RAW, RAW.tail(1)]))
        raw = RAW.copy()
        raw.loc[0, "close_price"] = 0
        with self.assertRaises(ValueError):
            prepare(raw)

    def test_minimum_history(self):
        with self.assertRaisesRegex(ValueError, "31 bougies"):
            predict(FRESH.tail(30), now=NOW)
        self.assertEqual(predict(FRESH.tail(31), now=NOW)["target_date"], "2026-12-10")

    def test_api_demo(self):
        with patch.dict(os.environ, {"LOCAL_CSV": str(DEMO)}), patch("main.predict", side_effect=predict_at_fixed_time):
            client = TestClient(app)
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/model").json()["model_version"], METADATA["model_version"])
            self.assertEqual(client.post("/predict", json={}).json()["data_mode"], "csv")
            self.assertEqual(client.post("/predict", json={"symbol": "ETHUSDT"}).status_code, 422)
            self.assertEqual(client.post("/predict", json={"store": True}).status_code, 400)

    def test_api_bigquery_fresh_and_stale(self):
        with patch.dict(os.environ, {"LOCAL_CSV": "", "ENABLE_STORAGE": "0"}), patch("main.predict", side_effect=predict_at_fixed_time):
            client = TestClient(app)
            with patch("main.get_market_data", return_value=FRESH):
                result = client.post("/predict", json={})
                self.assertEqual(result.status_code, 200)
                self.assertFalse(result.json()["is_stale"])
                self.assertFalse(result.json()["stored"])
                self.assertEqual(client.post("/predict", json={"store": True}).status_code, 400)
            with patch("main.get_market_data", return_value=RAW):
                self.assertEqual(client.post("/predict", json={}).status_code, 409)
            with patch("main.get_market_data", side_effect=RuntimeError("BigQuery inaccessible")):
                self.assertEqual(client.post("/predict", json={}).status_code, 503)

    def test_storage_optional(self):
        with patch.dict(os.environ, {"LOCAL_CSV": "", "ENABLE_STORAGE": "1"}), patch("main.predict", side_effect=predict_at_fixed_time), patch("main.get_market_data", return_value=FRESH):
            client = TestClient(app)
            with patch("main.save_prediction") as save:
                result = client.post("/predict", json={"store": True})
                self.assertEqual(result.status_code, 200)
                self.assertTrue(result.json()["stored"])
                save.assert_called_once()
            with patch("main.save_prediction", side_effect=RuntimeError("Ecriture impossible")):
                result = client.post("/predict", json={"store": True})
                self.assertEqual(result.status_code, 200)
                self.assertFalse(result.json()["stored"])
                self.assertIn("storage_warning", result.json())

    def test_storage_row_mapping(self):
        result = predict(FRESH, now=NOW)
        with patch("bigquery_client.get_client") as factory:
            client = factory.return_value.__enter__.return_value
            client.insert_rows_json.return_value = []
            save_prediction(result)
            table, rows = client.insert_rows_json.call_args.args
            self.assertEqual(table, "lioracrypt.dbt_dev_marts.ml_predictions")
            self.assertEqual(rows[0]["p_vente"], result["probabilities"]["vente"])
            self.assertNotIn("probabilities", rows[0])
            client.insert_rows_json.return_value = [{"errors": ["test"]}]
            with self.assertRaises(RuntimeError):
                save_prediction(result)


if __name__ == "__main__":
    unittest.main()
