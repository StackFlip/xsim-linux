"""Preservation checks only; these do not qualify the partial live observer."""
import json
import unittest
from unittest.mock import patch
from tools import observe_backboardd_unote_lifetime as observer


class PreservationTests(unittest.TestCase):
    def test_both_live_entry_points_refuse_before_side_effects(self):
        with patch.object(observer.base, 'owned_state', side_effect=AssertionError('live read')), \
             patch.object(observer.Path, 'mkdir', side_effect=AssertionError('write')):
            for entry,args in ((observer.main,()),(observer.run_inner,(1,))):
                with self.assertRaisesRegex(RuntimeError,'qualification incomplete'):
                    entry(*args)

    def test_deliver_displacement_matches_pinned_slot(self):
        self.assertTrue(observer.deliver_site_is_consistent())
        bad=dict(observer.DELIVER_SITE,callback_bss=0)
        self.assertFalse(observer.deliver_site_is_consistent(bad))

    def test_missing_stages_remain_explicit(self):
        extracted=observer.extract_unote_lifetime([],dict(outcome='observer-incomplete'))
        self.assertIn('consuming-receive',extracted['gaps'])
        result=observer.classification(extracted,{})
        self.assertEqual(result['classification'],'Unverified')

    def test_unqualified_join_cannot_claim_verified(self):
        event=dict(owner_word=1)
        extracted=dict(gaps=[],disabled_state_delete=dict(event=event),
                       delivered_events=[dict(event=event)],owner_before_consumption=1)
        result=observer.classification(extracted,{})
        self.assertEqual(result['classification'],'Partial')
        self.assertIn('qualification incomplete',result['qualification'])

    def test_parser_keeps_raw_records_and_final(self):
        row=dict(kind='kevent-entry',sequence=0)
        final=dict(outcome='incomplete')
        text='noise\nXSIM_KEVENT '+json.dumps(row)+'\nXSIM_FAULT_RESULT '+json.dumps(final)
        self.assertEqual(observer.parse_renderer_output(text),([row],final))
