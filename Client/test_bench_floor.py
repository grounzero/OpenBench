#!/usr/bin/env python3

# The bench floor: a worker that benches far below the test's reference speed is
# being slowed by something else on the machine, so it refuses the handout rather
# than play every game at a clock stretched to match. Run from Client/ with
#   ../venv/bin/python3 -m unittest test_bench_floor

import os
import unittest

from unittest import mock

import utils
import worker

SCALE_NPS = 6729000

class FakeConfig:
    def __init__(self, test_id):
        self.workload = { 'test' : {
            'id'           : test_id,
            'scale_nps'    : SCALE_NPS,
            'scale_method' : 'BASE',
            'dev'          : { 'name' : 'dev'  },
            'base'         : { 'name' : 'base' },
        }}

class BenchFloor(unittest.TestCase):

    def test_the_floor_is_off_unless_this_worker_sets_it(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop('OPENBENCH_BENCH_FLOOR', None)
            self.assertIsNone(worker.bench_floor())
        with mock.patch.dict(os.environ, { 'OPENBENCH_BENCH_FLOOR' : '' }):
            self.assertIsNone(worker.bench_floor())
        with mock.patch.dict(os.environ, { 'OPENBENCH_BENCH_FLOOR' : '0.85' }):
            self.assertEqual(worker.bench_floor(), 0.85)

    def test_a_malformed_floor_is_refused_by_name(self):
        for value in ('abc', '0', '1.5', '-0.2'):
            with mock.patch.dict(os.environ, { 'OPENBENCH_BENCH_FLOOR' : value }):
                with self.assertRaises(ValueError) as caught:
                    worker.bench_floor()
                self.assertIn('OPENBENCH_BENCH_FLOOR', str(caught.exception))

    def test_a_bench_near_the_reference_passes(self):
        self.assertIsNone(worker.bench_floor_breach(6201199, SCALE_NPS, 0.85))
        self.assertIsNone(worker.bench_floor_breach(int(SCALE_NPS * 0.85) + 1, SCALE_NPS, 0.85))
        self.assertIsNone(worker.bench_floor_breach(4058709, SCALE_NPS, None))

    def test_a_contended_bench_is_refused_with_its_numbers(self):
        message = worker.bench_floor_breach(4058709, SCALE_NPS, 0.85)
        self.assertIsNotNone(message)
        for part in ('4058709', '6729000', '39.7%', 'OPENBENCH_BENCH_FLOOR=0.85'):
            self.assertIn(part, message)

    def test_a_refused_bench_is_not_kept_and_the_next_handout_benches_again(self):
        config = FakeConfig(test_id=900001)
        speeds = iter([4105013, 4058709, 6315220, 6136472])
        floor  = { 'OPENBENCH_BENCH_FLOOR' : '0.85' }
        bench  = mock.patch.object(worker, 'safe_run_benchmarks', side_effect=lambda c, b, e: next(speeds))
        report = mock.patch.object(worker.ServerReporter, 'report_nps')
        with mock.patch.dict(os.environ, floor), bench, report as reported:
            with self.assertRaises(utils.OpenBenchContendedBenchException) as caught:
                worker.determine_scale_factor(config, 'dev', 'base')
            self.assertIn('4058709', str(caught.exception))
            self.assertNotIn(900001, worker.FIRST_BENCH)
            reported.assert_not_called()
            factor = worker.determine_scale_factor(config, 'dev', 'base')
            self.assertAlmostEqual(factor, SCALE_NPS / 6136472)
            self.assertEqual(worker.FIRST_BENCH[900001], (6315220, 6136472))
            reported.assert_called_once()

if __name__ == '__main__':
    unittest.main()
