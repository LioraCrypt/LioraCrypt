import os
import sys
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
from fastapi.testclient import TestClient

from features import FEATURES, SYMBOLS, build_features, make_target, prepare
from main import app
from predict import MODELS, predict
from bigquery_client import get_market_data, save_prediction

DEMO = Path(__file__).resolve().parents[1] / "demo/pairs.csv"
RAW = pd.read_csv(DEMO)
NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
# On décale les dates uniquement dans les tests pour simuler des bougies fraîches.
FRESH = RAW.copy()
for symbol in SYMBOLS:
    mask = FRESH.symbol == symbol
    dates = pd.to_datetime(FRESH.loc[mask, "trade_date"])
    FRESH.loc[mask, "trade_date"] = (dates + (pd.Timestamp("2026-12-11") - dates.max())).dt.strftime("%Y-%m-%d")


def fixed_predict(raw, symbol="BTCEUR", demo=False):
    return predict(raw, symbol, now=NOW, demo=demo)


class MVPTests(unittest.TestCase):
    def test_feature_order_no_future_and_target(self):
        for symbol in SYMBOLS:
            with self.subTest(symbol=symbol):
                df = prepare(RAW, symbol)
                X = build_features(df)
                self.assertEqual(list(X.columns), FEATURES)
                self.assertEqual(list(MODELS[symbol]["model"].feature_names_in_), FEATURES)
                pd.testing.assert_frame_equal(X.iloc[:-10], build_features(df.iloc[:-10]))
                self.assertTrue(pd.isna(make_target(df).iloc[-1]))

    def test_pair_isolation_and_selected_model(self):
        for symbol in SYMBOLS:
            with self.subTest(symbol=symbol):
                result = fixed_predict(RAW, symbol, demo=True)
                own = fixed_predict(RAW[RAW.symbol == symbol], symbol, demo=True)
                bundle = MODELS[symbol]
                X = build_features(prepare(RAW, symbol)).iloc[[-1]]
                self.assertEqual(result['symbol'], symbol)
                self.assertEqual(result['signal'], bundle['model'].predict(X)[0])
                self.assertEqual(result['model_version'], bundle['metadata']['model_version'])
                self.assertEqual(result['probabilities'], own['probabilities'])
                self.assertAlmostEqual(sum(result['probabilities'].values()), 1)

    def test_short_window(self):
        for symbol in SYMBOLS:
            full = fixed_predict(RAW, symbol, demo=True)
            short = fixed_predict(RAW[RAW.symbol == symbol].tail(31), symbol, demo=True)
            self.assertEqual(full['probabilities'], short['probabilities'])

    def test_demo_after_training(self):
        for symbol in SYMBOLS:
            with self.subTest(symbol=symbol):
                result = fixed_predict(RAW, symbol, demo=True)
                self.assertEqual(result['target_date'], '2026-12-11')
                self.assertEqual(result['as_of_date'], MODELS[symbol]['metadata']['last_label_date'])
                self.assertIn(result['signal'], ['achat', 'conserver', 'vente'])
                # Une prévision antérieure à la dernière cible d'entraînement est interdite.
                with self.assertRaisesRegex(ValueError, 'anterieure'):
                    fixed_predict(RAW[RAW.symbol == symbol].iloc[:-1], symbol, demo=True)

    def test_training_windows_and_selection(self):
        from train import training_window, HISTORY_YEARS
        history = pd.read_csv(DEMO.parents[1] / 'data/history.csv')
        validation = pd.read_csv(DEMO.parents[1] / 'artifacts/model_validation.csv')
        for symbol in SYMBOLS:
            meta = MODELS[symbol]['metadata']
            df = prepare(history, symbol)
            data = build_features(df).join(make_target(df)).dropna()
            cutoff = pd.Timestamp(meta['test_start_target_date'])
            train = training_window(data, cutoff, meta['history_years'])
            self.assertLess(train.index.max() + pd.Timedelta(days=1), cutoff)
            scores = validation[validation.symbol == symbol].groupby('history_years').f1_signaux.mean()
            self.assertEqual(list(scores.index), HISTORY_YEARS)
            self.assertEqual(int(scores.idxmax()), meta['history_years'])
            self.assertEqual(meta['last_label_date'], str(df.index.max().date()))
            final = training_window(data, df.index.max() + pd.Timedelta(days=1), meta['history_years'])
            self.assertEqual(len(final), meta['train_rows'])

    def test_stale_rejected_for_all(self):
        for symbol in SYMBOLS:
            with self.assertRaisesRegex(ValueError, 'non a jour'):
                fixed_predict(RAW, symbol)
            self.assertEqual(fixed_predict(FRESH, symbol)['target_date'], '2026-12-12')

    def test_gap_duplicate_or_invalid_price(self):
        raw = RAW[RAW.symbol == 'ETHUSDT'].copy()
        with self.assertRaises(ValueError):
            prepare(raw.drop(index=raw.index[10]), 'ETHUSDT')
        with self.assertRaises(ValueError):
            prepare(pd.concat([raw, raw.tail(1)]), 'ETHUSDT')
        raw.loc[raw.index[0], 'close_price'] = 0
        with self.assertRaises(ValueError):
            prepare(raw, 'ETHUSDT')
        # Un défaut sur ETH ne doit pas contaminer BTC.
        prepare(pd.concat([RAW[RAW.symbol == 'BTCEUR'], raw]), 'BTCEUR')

    def test_minimum_history_and_unknown_pair(self):
        with self.assertRaisesRegex(ValueError, '31 bougies'):
            fixed_predict(FRESH[FRESH.symbol == 'SOLEUR'].tail(30), 'SOLEUR')
        with self.assertRaisesRegex(ValueError, 'non supportee'):
            fixed_predict(FRESH, 'DOGEUSDT')
        with self.assertRaisesRegex(ValueError, 'Aucune bougie'):
            fixed_predict(FRESH[FRESH.symbol == 'SOLEUR'], 'SOLUSDT')

    def test_api_all_pairs_and_metadata(self):
        with patch.dict(os.environ, {'LOCAL_CSV': str(DEMO)}), patch('main.predict', side_effect=fixed_predict):
            client = TestClient(app)
            self.assertEqual(client.get('/health').status_code, 200)
            self.assertEqual(client.get('/pairs').json()['symbols'], list(SYMBOLS))
            for symbol in SYMBOLS:
                result = client.post('/predict', json={'symbol': symbol})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()['symbol'], symbol)
                self.assertEqual(result.json()['data_mode'], 'csv')
                self.assertEqual(client.get('/model', params={'symbol': symbol}).json()['symbol'], symbol)
            self.assertEqual(client.post('/predict', json={}).json()['symbol'], 'BTCEUR')
            self.assertEqual(client.post('/predict', json={'symbol': 'DOGEUSDT'}).status_code, 422)
            self.assertEqual(client.get('/model', params={'symbol': 'DOGEUSDT'}).status_code, 422)
            self.assertEqual(client.post('/predict', json={'store': True}).status_code, 400)

    def test_api_bigquery_selection_and_errors(self):
        with patch.dict(os.environ, {'LOCAL_CSV': '', 'ENABLE_STORAGE': '0'}), patch('main.predict', side_effect=fixed_predict):
            client = TestClient(app)
            for symbol in SYMBOLS:
                with patch('main.get_market_data', return_value=FRESH[FRESH.symbol == symbol]) as read:
                    response = client.post('/predict', json={'symbol': symbol})
                    self.assertEqual(response.status_code, 200)
                    read.assert_called_once_with(symbol)
            with patch('main.get_market_data', return_value=RAW):
                self.assertEqual(client.post('/predict', json={'symbol': 'SOLUSDT'}).status_code, 409)
            with patch('main.get_market_data', side_effect=RuntimeError('test')), self.assertLogs('main', level='ERROR'):
                self.assertEqual(client.post('/predict', json={}).status_code, 503)

    def test_bigquery_parameterized_query(self):
        # Bibliothèque simulée : aucun accès ni frais GCP durant les tests.
        google = types.ModuleType('google')
        cloud = types.ModuleType('google.cloud')
        bq = Mock()
        google.cloud = cloud
        cloud.bigquery = bq
        with patch.dict(sys.modules, {'google': google, 'google.cloud': cloud, 'google.cloud.bigquery': bq}), patch('bigquery_client.get_client') as factory:
            client = factory.return_value.__enter__.return_value
            rows = client.query.return_value.result.return_value
            rows.__iter__ = Mock(return_value=iter([{'symbol': 'ETHUSDT'}]))
            rows.schema = [types.SimpleNamespace(name='symbol')]
            result = get_market_data('ETHUSDT')
            self.assertEqual(result.symbol.iloc[0], 'ETHUSDT')
            bq.ScalarQueryParameter.assert_called_once_with('symbol', 'STRING', 'ETHUSDT')
            self.assertIn('symbol = @symbol', client.query.call_args.args[0])
            self.assertEqual(bq.QueryJobConfig.call_args.kwargs['maximum_bytes_billed'], 1_000_000_000)
        with self.assertRaises(ValueError):
            get_market_data('DOGEUSDT')

    def test_storage_optional(self):
        with patch.dict(os.environ, {'LOCAL_CSV': '', 'ENABLE_STORAGE': '1'}), patch('main.predict', side_effect=fixed_predict), patch('main.get_market_data', return_value=FRESH):
            client = TestClient(app)
            with patch('main.save_prediction') as save:
                result = client.post('/predict', json={'symbol': 'SOLUSDT', 'store': True})
                self.assertEqual(result.status_code, 200)
                self.assertTrue(result.json()['stored'])
                self.assertEqual(save.call_args.args[0]['symbol'], 'SOLUSDT')
            with patch('main.save_prediction', side_effect=RuntimeError('test')), self.assertLogs('main', level='ERROR'):
                result = client.post('/predict', json={'symbol': 'ETHUSDT', 'store': True})
                self.assertEqual(result.status_code, 200)
                self.assertFalse(result.json()['stored'])
                self.assertIn('storage_warning', result.json())

    def test_storage_row_mapping(self):
        result = fixed_predict(FRESH, 'ETHUSDT')
        with patch('bigquery_client.get_client') as factory:
            client = factory.return_value.__enter__.return_value
            client.insert_rows_json.return_value = []
            save_prediction(result)
            table, rows = client.insert_rows_json.call_args.args
            self.assertEqual(table, 'lioracrypt.dbt_dev_marts.ml_predictions')
            self.assertEqual(rows[0]['symbol'], 'ETHUSDT')
            self.assertEqual(rows[0]['p_vente'], result['probabilities']['vente'])
            client.insert_rows_json.return_value = [{'errors': ['test']}]
            with self.assertRaises(RuntimeError):
                save_prediction(result)


if __name__ == '__main__':
    unittest.main()
