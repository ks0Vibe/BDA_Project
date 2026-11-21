"""Проверки временных границ, дефектов, запрета утечки и бизнес-порога."""
import unittest

import numpy as np
import pandas as pd

from churn_project.data import clean_frame, parse_dates
from churn_project.features import FEATURES, FORBIDDEN, historical, label_at_cutoff
from churn_project.io import read_json
from churn_project.modeling import choose_threshold


class PipelineTests(unittest.TestCase):
    def test_label_boundaries_and_early_churn_exclusion(self):
        truth = pd.DataFrame({'subscriber_key': ['early', 'at_cutoff', 'last_day', 'right_boundary', 'never'],
                              'churn_day_index': [89, 90, 119, 120, -1]})
        result = label_at_cutoff(truth, 90, 30).set_index('subscriber_key')
        self.assertNotIn('early', result.index)
        self.assertEqual(result.churned.to_dict(), {'at_cutoff': 1, 'last_day': 1, 'right_boundary': 0, 'never': 0})

    def test_future_and_not_yet_ingested_events_are_excluded(self):
        df = pd.DataFrame({'event': pd.to_datetime(['2025-09-28', '2025-09-29', '2025-09-28', '2025-07-01']),
                           'ingest': pd.to_datetime(['2025-09-28', '2025-09-29', '2025-09-30', '2025-07-01'])})
        result = historical(df, 'event', pd.Timestamp('2025-09-29'), 60, 'ingest')
        self.assertEqual(result.index.tolist(), [0])

    def test_mixed_dates(self):
        values = parse_dates(pd.Series(['2025-09-28 12:00:00', '28.09.2025 12:00:00', 'bad']))
        self.assertEqual(values.iloc[0], values.iloc[1])
        self.assertTrue(pd.isna(values.iloc[2]))

    def test_ticket_conflict_and_invalid_closure(self):
        frame = pd.DataFrame({'ticket_id': [1, 1, 2], 'subscriber_key': ['SUB000000001'] * 3,
            'created_ts': ['2025-09-01'] * 3, 'closed_ts': ['2025-09-02', '2025-09-03', '2025-08-31'],
            'channel': ['PHONE', 'phone', 'CHAT '], 'category': ['quality'] * 3,
            'resolution_code': ['RC1', 'RC9', 'RC2'], 'retention_contact': [True, True, False]})
        result, stats = clean_frame(frame, 'tickets', read_json('config.json'))
        self.assertEqual(len(result), 2)
        self.assertEqual(result.loc[result.ticket_id == 1, 'resolution_code'].item(), 'RC1')
        self.assertTrue(pd.isna(result.loc[result.ticket_id == 2, 'closed_ts'].item()))
        self.assertEqual(stats['duplicate_keys'], 1)
        self.assertEqual(result.channel.tolist(), ['phone', 'chat'])

    def test_explicit_feature_allowlist(self):
        self.assertFalse(set(FEATURES) & FORBIDDEN)
        self.assertEqual(len(FEATURES), len(set(FEATURES)))

    def test_business_threshold_is_cost_minimum(self):
        cfg = read_json('config.json')
        threshold, curve = choose_threshold(np.array([0, 0, 1, 1]), np.array([.1, .4, .3, .8]), cfg)
        selected = curve.loc[np.isclose(curve.threshold, threshold)].iloc[0]
        self.assertEqual(selected.cost, curve.cost.min())


if __name__ == '__main__':
    unittest.main()
