"""Reproducible checks for the native simulation. No display or saved game needed."""
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from native.model import (
    ACTIONS, GOALS, LEVELS, LIMIT, SIZE, SAVE_VERSION, Arena, Brain, Episode, Learner,
    evaluate, load_state, run_episode, save_state,
)


class ForagingTests(unittest.TestCase):
    def setUp(self):
        self.arena = Arena(42)
        self.agent = Learner()

    def at(self, point, goal=0):
        self.assertFalse(self.arena.blocked(*point))
        with patch.object(self.arena, "start", return_value=point):
            return Episode(self.arena, self.agent, goal_index=goal)

    def test_all_open_cells_and_food_are_reachable_in_multiple_layouts(self):
        for seed in (0, 42, 43, 44, 999):
            with self.subTest(seed=seed):
                arena = Arena(seed)
                self.assertEqual(len(arena.blocks), 27)
                self.assertEqual(len(arena.open), SIZE**2*LEVELS - sum(arena.blocks.values()))
                self.assertEqual(arena.reachable(), set(arena.open))
                self.assertTrue(set(GOALS) <= set(arena.open))

    def test_obstacle_ranges_agree_with_collision_sensors(self):
        for x, z, h in self.arena.open:
            ranges = self.arena.ranges(x, z, h)
            self.assertEqual(len(ranges), 6)
            for distance, (_, dx, dz, dh) in zip(ranges, ACTIONS):
                self.assertEqual(distance == .5, self.arena.blocked(x+dx, z+dz, h+dh))
                cells = int(distance)
                self.assertTrue(self.arena.blocked(x+(cells+1)*dx, z+(cells+1)*dz, h+(cells+1)*dh))
                self.assertFalse(self.arena.blocked(x+cells*dx, z+cells*dz, h+cells*dh))

    def test_wall_and_obstacle_collisions_preserve_position_and_reduce_value(self):
        # All obstacles are interior, so the topmost one has an open cell above it.
        ox, oz = min(self.arena.blocks, key=lambda p: p[1])
        for start, action in (((0, 0, 0), 0), ((ox, oz-1, 0), 2),
                              ((0, 0, LEVELS-1), 4), ((0, 0, 0), 5)):
            with self.subTest(start=start):
                episode = self.at(start)
                self.assertTrue(episode.blocked[action])
                self.assertTrue(episode.step(action))
                self.assertEqual(episode.position, start)
                self.assertEqual(episode.hits, 1)
                self.assertEqual(episode.climbs + episode.descents + episode.overflights, 0)
                self.assertLess(episode.reward, 0)
                self.assertLess(self.agent.values(episode.key)[action], 0)

    def test_climb_over_a_ridge_then_descend_on_the_other_side(self):
        x, z = next((x, z) for (x, z), n in self.arena.blocks.items()
                    if n == 1 and (x-1, z) not in self.arena.blocks and (x+1, z) not in self.arena.blocks)
        flight = self.at((x-1, z, 0))
        self.assertTrue(flight.step(1))
        self.assertFalse(flight.step(4))
        self.assertFalse(flight.step(1))
        self.assertEqual(flight.position, (x, z, 1))
        self.assertTrue(flight.step(5))
        self.assertEqual(flight.position, (x, z, 1))
        self.assertFalse(flight.step(1))
        self.assertFalse(flight.step(5))
        self.assertEqual(flight.position, (x+1, z, 0))
        self.assertEqual((flight.climbs, flight.descents, flight.overflights), (1, 1, 1))
        self.assertEqual(flight.hits, 2)

    def test_ceiling_high_column_forces_a_detour(self):
        x, z = next(p for p, n in self.arena.blocks.items() if n == LEVELS)
        flight = self.at((x-1, z, LEVELS-1))
        self.assertTrue(flight.step(1))
        self.assertTrue(flight.step(4))
        for action in (0, 1, 1, 2):
            self.assertFalse(flight.step(action))
        self.assertEqual(flight.position, (x+1, z, LEVELS-1))
        self.assertFalse(any(p[:2] == (x, z) for p in flight.trail))

    def test_food_requires_matching_the_target_altitude(self):
        x, z, h = GOALS[1]
        flight = self.at((x-1, z, h-1), goal=1)
        flight.step(1)
        self.assertFalse(flight.done)
        self.assertEqual(flight.distance, 1)
        flight.step(4)
        self.assertTrue(flight.success)
        self.assertEqual(flight.trail[-1], flight.food)

    def test_food_is_rewarded_once_and_logged_once(self):
        x, z, h = GOALS[0]
        episode = self.at((x, z+1, h))
        key = episode.key
        episode.step(0)
        self.assertTrue(episode.success and episode.done)
        self.assertGreater(episode.reward, 7)
        self.assertGreater(self.agent.values(key)[0], 0)
        self.assertIsNone(episode.step())
        self.assertEqual(self.agent.episodes, 1)
        self.assertEqual(self.agent.history, [dict(success=True, steps=1, hits=0)])

    def test_timeout_limits_unsuccessful_trials(self):
        episode = self.at((0, 0, 0))
        for _ in range(LIMIT + 3):
            episode.step(0)
        self.assertTrue(episode.done)
        self.assertFalse(episode.success)
        self.assertEqual(episode.steps, LIMIT)
        self.assertEqual(self.agent.history, [dict(success=False, steps=LIMIT, hits=LIMIT)])

    def test_sensor_changes_affect_activity_and_choice_with_equal_learned_values(self):
        choices = []
        for dh in (-1., 1.):
            brain = Brain()
            for _ in range(50):
                brain.step(0., 0., dh, [0]*6, 0., 1.)
            self.assertTrue(np.all(np.abs(brain.activity) <= 1))
            choices.append(self.agent.choose("3,3,1,0", brain, random.Random(5), learning=False))
        self.assertEqual(choices, [5, 4])

    def test_wind_sensing_and_exposure_grow_with_height(self):
        flights = [Episode(Arena(wind=w), self.agent, seed=100) for w in range(3)]
        calm, breeze, strong = flights
        self.assertEqual(calm.position, strong.position)
        self.assertEqual(calm.food, strong.food)
        self.assertEqual(calm.wind_chance, 0)
        self.assertLess(0, breeze.wind_chance)
        self.assertLess(breeze.wind_chance, strong.wind_chance)
        self.assertFalse(np.array_equal(calm.brain.activity, strong.brain.activity))
        self.arena.wind = 2
        self.assertLess(self.at((0, 0, 0)).wind_chance, self.at((0, 0, LEVELS-1)).wind_chance)

    def test_gust_redirects_a_climb_into_a_column_and_penalizes_the_choice(self):
        self.arena.wind = 2
        x, z = min(self.arena.blocks)
        e = self.at((x-1, z, 0))
        with patch.object(e.wind_rng, "random", return_value=0.):
            self.assertTrue(e.step(4))
        self.assertTrue(e.gust)
        self.assertEqual((e.action, e.actual_action, e.gusts), (4, 1, 1))
        self.assertEqual((e.position, e.climbs, e.hits), ((x-1, z, 0), 0, 1))
        self.assertLess(self.agent.values(e.key)[4], 0)
        self.assertEqual(self.agent.values(e.key)[1], 0)
        with patch.object(e.wind_rng, "random", return_value=.99):
            self.assertFalse(e.step(4))
        self.assertFalse(e.gust)
        self.assertEqual((e.actual_action, e.climbs, e.gusts), (4, 1, 1))

    def test_wind_can_carry_the_fly_to_food_in_any_horizontal_direction(self):
        self.arena.wind = 1
        x, z, h = GOALS[0]
        for i, (_, dx, dz, _) in enumerate(ACTIONS[:4]):
            self.arena.wind_direction = i
            e = self.at((x-dx, z-dz, h))
            key = e.key
            with patch.object(e.wind_rng, "random", return_value=0.):
                e.step(4)
            self.assertEqual(e.actual_action, i)
            self.assertEqual(e.position, e.food)
            self.assertTrue(e.success and e.done and e.gust)
            self.assertGreater(self.agent.values(key)[4], 0)

    def test_weather_repeats_independently_of_policy_randomness(self):
        self.arena.wind = 2
        a = Episode(self.arena, self.agent, seed="evaluation:7", learning=False)
        b = Episode(self.arena, self.agent, seed="evaluation:7", learning=False)
        for _ in range(50):
            b.rng.random()
            a.step(0)
            b.step(0)
            self.assertEqual((a.gust, a.position), (b.gust, b.position))
        self.assertGreater(a.gusts, 0)
        self.assertLess(a.gusts, a.steps)
        self.assertFalse(any(self.arena.blocked(*p) for p in a.trail))

    def test_training_in_wind_improves_on_fixed_windy_starts(self):
        self.arena.wind = 2
        before = evaluate(self.arena, self.agent)
        for seed in range(100, 300):
            run_episode(self.arena, self.agent, seed=seed)
        after = evaluate(self.arena, self.agent)
        self.assertGreater(after["wins"], before["wins"])
        self.assertLess(after["steps"], before["steps"])
        self.assertEqual(after, evaluate(self.arena, self.agent))
        self.assertEqual(self.agent.episodes, 200)

    def test_observation_and_evaluation_leave_practice_untouched(self):
        for seed in range(100, 140):
            run_episode(self.arena, self.agent, seed=seed)
        previous = json.dumps(self.agent.serialize(), sort_keys=True)
        observed = run_episode(self.arena, self.agent, learning=False, seed=70)
        self.assertTrue(observed.done)
        self.assertEqual(evaluate(self.arena, self.agent), evaluate(self.arena, self.agent))
        self.assertEqual(previous, json.dumps(self.agent.serialize(), sort_keys=True))

    def test_practice_finds_more_food_with_fewer_collisions_on_fixed_evaluation(self):
        baseline = evaluate(self.arena, self.agent)
        for seed in range(100, 300):
            run_episode(self.arena, self.agent, seed=seed)
        after = evaluate(self.arena, self.agent)
        self.assertEqual(self.agent.episodes, 200)
        self.assertGreater(after["rate"], baseline["rate"] + .3)
        self.assertLess(after["hits"], baseline["hits"] * .5)
        self.assertLess(after["steps"], baseline["steps"] * .5)
        self.assertGreater(after["crossings"], baseline["crossings"])
        flights = [run_episode(self.arena, self.agent, learning=False, seed=f"evaluation:{i}",
                               goal_index=i % len(GOALS)) for i in range(40)]
        crossings = 0
        for flight in flights:
            self.assertFalse(any(self.arena.blocked(*p) for p in flight.trail))
            over = sum(a[:2] != b[:2] and b[:2] in self.arena.blocks
                       for a, b in zip(flight.trail, flight.trail[1:]))
            self.assertEqual(flight.overflights, over)
            crossings += int(flight.success and over > 0)
        self.assertEqual(crossings, after["crossings"])
        self.assertTrue(any(f.success and f.climbs and f.descents and f.overflights
                            and not f.hits and f.trail[0][2] == f.food[2] == 0 for f in flights))

    def test_disk_round_trip_restores_arena_and_policy(self):
        arena = Arena(43, wind=1, wind_direction=3)
        for seed in range(100, 180):
            run_episode(arena, self.agent, seed=seed)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "session.json"
            save_state(path, arena, self.agent)
            restored_arena, restored = load_state(path)
        self.assertEqual(restored_arena.obstacles, arena.obstacles)
        self.assertEqual((restored_arena.wind, restored_arena.wind_direction), (1, 3))
        self.assertEqual(restored.serialize(), self.agent.serialize())
        self.assertEqual({int(k.split(",")[2]) for k in restored.q}, set(range(LEVELS)))
        self.assertTrue(all(len(row) == 6 for row in restored.q.values()))
        self.assertEqual(evaluate(restored_arena, restored), evaluate(arena, self.agent))

    def test_existing_3d_save_defaults_to_calm_and_bad_wind_is_rejected(self):
        run_episode(self.arena, self.agent, seed=100)
        saved = dict(version=SAVE_VERSION, arena_seed=42, agent=self.agent.serialize())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "flight.json"
            path.write_text(json.dumps(saved))
            arena, agent = load_state(path)
            self.assertEqual((arena.wind, arena.wind_direction), (0, 1))
            self.assertEqual(agent.serialize(), self.agent.serialize())
            for key, invalid in (("wind", 3), ("wind", True), ("wind_direction", -1),
                                 ("wind_direction", 4), ("wind_direction", "north")):
                path.write_text(json.dumps({**saved, key: invalid}))
                with self.assertRaises(ValueError):
                    load_state(path)

    def test_failed_save_preserves_previous_experiment_and_unrelated_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            unrelated = path.with_suffix(".tmp")
            unrelated.write_text("unrelated")
            save_state(path, self.arena, self.agent)
            previous = path.read_bytes()
            run_episode(self.arena, self.agent)
            with patch("native.model.os.replace", side_effect=OSError("cannot replace")):
                with self.assertRaises(OSError):
                    save_state(path, self.arena, self.agent)
            self.assertEqual(path.read_bytes(), previous)
            self.assertEqual(unrelated.read_text(), "unrelated")
            self.assertEqual(set(path.parent.iterdir()), {path, unrelated})

    def test_malformed_experiments_raise_recoverable_validation_errors(self):
        experiment = dict(version=SAVE_VERSION, arena_seed=42)
        invalid = [dict(experiment, agent=dict(self.agent.serialize(), q={key: row}))
                   for key, row in (("0,0,0,0", [0]*5 + [10**400]), ("0,0,4,0", [0]*6),
                                    ("0,0,0", [0]*4), ("0,0,0,0", [0]*4))]
        invalid.append(dict(experiment, version=1, agent=self.agent.serialize()))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            for value in (None, [], False, experiment, *invalid):
                with self.subTest(value=value):
                    path.write_text(json.dumps(value))
                    with self.assertRaises(ValueError):
                        load_state(path)


if __name__ == "__main__":
    unittest.main()
