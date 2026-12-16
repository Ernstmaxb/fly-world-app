"""Deterministic foraging environment and hybrid recurrent / Q-learning controller.

No UI imports: experiments can be reproduced without launching a window.
"""
from __future__ import annotations

import json
import math
import os
import random
from collections import deque
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

SIZE = 13
LEVELS = 4
LIMIT = 90
ACTIONS = (("NORTH", 0, -1, 0), ("EAST", 1, 0, 0), ("SOUTH", 0, 1, 0),
           ("WEST", -1, 0, 0), ("UP", 0, 0, 1), ("DOWN", 0, 0, -1))
GOALS = ((2, 2, 0), (10, 10, 2), (2, 10, 1), (10, 2, 0))
SAVE_VERSION = 2
# Chance of a downwind push on each flight level, from floor to ceiling.
WIND_CHANCES = ((0., 0., 0., 0.), (.08, .11, .14, .17), (.16, .22, .28, .34))
CIRCUIT = json.loads(Path(__file__).with_name("circuit.json").read_text())
NODE_IDS = CIRCUIT["nodes"]
EDGES = np.asarray(CIRCUIT["edges"], dtype=np.float64)
RECURRENT = np.zeros((48, 48))
for _a, _b, _w in EDGES:
    RECURRENT[int(_b), int(_a)] += _w
RECURRENT /= 1 + np.abs(RECURRENT).sum(axis=1, keepdims=True)


class Arena:
    def __init__(self, seed=42, wind=0, wind_direction=1):
        if type(wind) is not int or wind not in range(len(WIND_CHANCES)):
            raise ValueError("Invalid wind strength")
        if type(wind_direction) is not int or wind_direction not in range(4):
            raise ValueError("Invalid wind direction")
        self.seed = seed
        self.wind = wind
        self.wind_direction = wind_direction  # Direction the air moves toward.
        # A column of height n occupies levels 0 through n-1. Low ridges
        # reward climbing, and ceiling-high columns require lateral detours.
        self.blocks = {}
        rng = random.Random(seed)
        ridge = rng.randint(5, 7)
        for z in range(2, 11):
            self.blocks[ridge, z] = rng.choice((1, 1, 2))
        for start in (1, 8):
            z = rng.randint(5, 7)
            for x in range(start, start+4):
                self.blocks[x, z] = rng.choice((1, 2, 2, 3))
        sites = [(x, z) for x in range(1, SIZE-1) for z in range(1, SIZE-1)
                 if (x, z) not in self.blocks and
                 all(abs(gx-x)+abs(gz-z) > 1 for gx, gz, _ in GOALS)]
        rng.shuffle(sites)
        # Separated tall columns cannot form a closed ring on the top level.
        for height in (4, 4, 4, 4, 3, 3, 2, 2, 1, 1):
            while True:
                x, z = sites.pop()
                if height != LEVELS or all(max(abs(x-bx), abs(z-bz)) > 1 for bx, bz in self.blocks
                                           if self.blocks[bx, bz] == LEVELS):
                    self.blocks[x, z] = height
                    break
        self.obstacles = [(x, z, n-.1) for (x, z), n in self.blocks.items()]
        self.open = [(x, z, h) for h in range(LEVELS) for z in range(SIZE)
                     for x in range(SIZE) if not self.blocked(x, z, h)]
        self.starts = {g: [p for p in self.open if math.dist(p, g) >= 5] for g in GOALS}

    def blocked(self, x, z, h):
        return not (0 <= x < SIZE and 0 <= z < SIZE and self.blocks.get((x, z), 0) <= h < LEVELS)

    def reachable(self):
        seen, todo = {(0, 0, 0)}, deque([(0, 0, 0)])
        while todo:
            x, z, h = todo.popleft()
            for _, dx, dz, dh in ACTIONS:
                p = (x+dx, z+dz, h+dh)
                if not self.blocked(*p) and p not in seen:
                    seen.add(p)
                    todo.append(p)
        return seen

    def start(self, rng, food):
        return rng.choice(self.starts[food])

    def ranges(self, x, z, h):
        """Ground-truth distance to the first solid face on each of six axes."""
        out = []
        for _, dx, dz, dh in ACTIONS:
            distance = 1
            while not self.blocked(x+dx*distance, z+dz*distance, h+dh*distance):
                distance += 1
            out.append(distance-.5)
        return out


class Brain:
    def __init__(self):
        self.activity = np.zeros(48)
        self.motor = np.zeros(len(ACTIONS))

    def step(self, dx, dz, dh, blocked, reward, distance, wind_chance=0., wind_direction=1):
        # Six groups of eight cells share the fixed recurrent network.
        # Each receives a directional cue, a contact sensor and reward feedback.
        inputs = np.empty((len(ACTIONS), 8))
        inputs[:, :4] = np.asarray((-dz, dx, dz, -dx, dh, -dh))[:, None]
        contacts = np.asarray(blocked)[:, None]
        inputs[:, 4:6] = -.8*contacts
        inputs[:, 6:] = reward*.4+(1-distance)*.35
        # A directional cue gently favours steering into the wind. The Q table
        # still learns the cost or benefit of attempted moves from their results.
        inputs[wind_direction, :4] -= wind_chance
        inputs[(wind_direction+2) % 4, :4] += wind_chance
        # Impact feedback briefly inhibits all cells facing a solid surface.
        # This lets even an unfamiliar frozen policy respond to a collision.
        if reward < -.5:
            inputs -= contacts
        inputs[:, 1::2] *= .8
        self.activity = .45*self.activity + .55*np.tanh(RECURRENT @ self.activity*1.3 + inputs.ravel())
        self.motor = self.activity.reshape(len(ACTIONS), 8).mean(axis=1)


class Learner:
    def __init__(self):
        self.q = {}
        self.episodes = 0
        self.history = []

    @property
    def epsilon(self):
        return max(.10, .55*math.exp(-self.episodes/350))

    def values(self, key):
        return self.q.get(key, (0.,)*len(ACTIONS))

    def scores(self, key, brain):
        return np.asarray(self.values(key)) + .025*brain.motor

    def choose(self, key, brain, rng, learning):
        if learning and rng.random() < self.epsilon:
            return rng.randrange(len(ACTIONS))
        scores = self.scores(key, brain)
        best = np.flatnonzero(scores >= scores.max()-1e-8)
        return int(rng.choice(best))

    def update(self, key, action, reward, next_key, done):
        row = list(self.values(key))
        target = reward + (0 if done else .97*max(self.values(next_key)))
        row[action] += .28*(target-row[action])
        self.q[key] = row

    def record(self, success, steps, hits):
        self.episodes += 1
        self.history.append(dict(success=bool(success), steps=steps, hits=hits))
        self.history = self.history[-400:]

    def serialize(self):
        return dict(version=SAVE_VERSION, episodes=self.episodes, q=self.q, history=self.history)

    @classmethod
    def restore(cls, saved):
        if not isinstance(saved, dict) or saved.get("version") != SAVE_VERSION:
            raise ValueError("Unsupported learning format")
        agent = cls()
        episodes, q, history = saved.get("episodes"), saved.get("q"), saved.get("history")
        if type(episodes) is not int or not 0 <= episodes < 10**9 or not isinstance(q, dict) or len(q) > SIZE**2*LEVELS*len(GOALS):
            raise ValueError("Invalid learned state")
        for key, values in q.items():
            try:
                x, z, h, goal = map(int, key.split(","))
            except (ValueError, AttributeError):
                raise ValueError("Invalid state key") from None
            if not (0 <= x < SIZE and 0 <= z < SIZE and 0 <= h < LEVELS and 0 <= goal < len(GOALS)):
                raise ValueError("State outside arena")
            if not isinstance(values, list) or len(values) != len(ACTIONS) or any(type(v) not in (int, float) or abs(v) > 100 or not math.isfinite(v) for v in values):
                raise ValueError("Invalid action values")
        if not isinstance(history, list) or any(not isinstance(h, dict) or type(h.get("success")) is not bool
                or type(h.get("steps")) is not int or not 0 < h["steps"] <= LIMIT
                or type(h.get("hits")) is not int or not 0 <= h["hits"] <= h["steps"] for h in history):
            raise ValueError("Invalid trial history")
        agent.q = {k: list(v) for k, v in q.items()}
        agent.episodes, agent.history = episodes, history[-400:]
        return agent


class Episode:
    def __init__(self, arena, agent, seed=1, learning=True, goal_index=None):
        self.arena, self.agent, self.learning = arena, agent, learning
        self.rng = random.Random(seed)
        # Keep the weather sequence independent of exploration and tie breaks.
        self.wind_rng = random.Random(f"wind:{seed}")
        self.goal_index = self.rng.randrange(len(GOALS)) if goal_index is None else goal_index
        self.food = GOALS[self.goal_index]
        self.x, self.z, self.h = arena.start(self.rng, self.food)
        self.brain = Brain()
        self.steps = self.hits = self.action = 0
        self.actual_action = self.gusts = 0
        self.gust = False
        self.climbs = self.descents = self.overflights = 0
        self.reward = self.total_reward = 0.
        self.done = self.success = False
        self.trail = [self.position]
        self.experience = []
        self.observe()
        self.action_values = self.agent.scores(self.key, self.brain)

    @property
    def position(self):
        return self.x, self.z, self.h

    @property
    def key(self):
        return f"{self.x},{self.z},{self.h},{self.goal_index}"

    @property
    def distance(self):
        return math.dist(self.position, self.food)

    @property
    def wind_chance(self):
        return WIND_CHANCES[self.arena.wind][self.h]

    def observe(self):
        self.blocked = [int(self.arena.blocked(self.x+dx, self.z+dz, self.h+dh)) for _, dx, dz, dh in ACTIONS]
        self.brain.step((self.food[0]-self.x)/12, (self.food[1]-self.z)/12,
                        (self.food[2]-self.h)/(LEVELS-1), self.blocked, self.reward, self.distance/18,
                        self.wind_chance, self.arena.wind_direction)

    def step(self, action=None):
        if self.done:
            return None
        old, before = self.key, self.distance
        self.action_values = self.agent.scores(old, self.brain).copy()
        self.action = self.agent.choose(old, self.brain, self.rng, self.learning) if action is None else action
        # A push replaces one movement, so it cannot jump through a wall.
        # Count diversions only if the fly intended to go another way.
        downwind = self.arena.wind_direction
        self.gust = self.wind_rng.random() < self.wind_chance and self.action != downwind
        self.gusts += self.gust
        self.actual_action = downwind if self.gust else self.action
        _, dx, dz, dh = ACTIONS[self.actual_action]
        collision = self.arena.blocked(self.x+dx, self.z+dz, self.h+dh)
        if collision:
            self.hits += 1
        else:
            self.x += dx
            self.z += dz
            self.h += dh
            self.climbs += dh > 0
            self.descents += dh < 0
            self.overflights += dh == 0 and (self.x, self.z) in self.arena.blocks
        self.steps += 1
        self.success = self.position == self.food
        self.done = self.success or self.steps >= LIMIT
        self.reward = (8 if self.success else -.8 if collision else -.06) + .24*(before-.97*self.distance)
        self.total_reward += self.reward
        if self.learning:
            transition = old, self.action, self.reward, self.key, self.success
            self.agent.update(*transition)
            self.experience.append(transition)
        self.trail.append(self.position)
        self.observe()
        if self.done and self.learning:
            # Propagate the food reward along this fly's actual trajectory.
            # A timeout truncates observation and is not a terminal food state.
            for _ in range(3):
                for transition in reversed(self.experience):
                    self.agent.update(*transition)
            self.agent.record(self.success, self.steps, self.hits)
        return collision


def run_episode(arena, agent, **options):
    episode = Episode(arena, agent, **options)
    while not episode.done:
        episode.step()
    return episode


def evaluate(arena, agent, count=40):
    # Tagged seeds distinguish evaluation runs from integer-seeded practice.
    results = [run_episode(arena, agent, seed=f"evaluation:{i}", learning=False, goal_index=i % len(GOALS)) for i in range(count)]
    return summarize(results)


def summarize(results):
    return dict(count=len(results), wins=sum(e.success for e in results),
                crossings=sum(e.success and e.overflights > 0 for e in results),
                rate=sum(e.success for e in results)/len(results),
                steps=sum(e.steps for e in results)/len(results),
                hits=sum(e.hits for e in results)/len(results))


def save_state(path, arena, agent):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(version=SAVE_VERSION, arena_seed=arena.seed, wind=arena.wind,
                           wind_direction=arena.wind_direction, agent=agent.serialize()), allow_nan=False)
    # Each window writes to its own sibling file before replacing the saved state.
    handle = NamedTemporaryFile(mode="w", dir=path.parent, delete=False)
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(data)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def load_state(path):
    saved = json.loads(Path(path).read_text())
    if not isinstance(saved, dict) or saved.get("version") != SAVE_VERSION or type(saved.get("arena_seed")) is not int or not 0 <= saved["arena_seed"] < 10**9:
        raise ValueError("Invalid experiment file")
    # Existing 3D experiments have no wind settings. Resume them in calm air.
    arena = Arena(saved["arena_seed"], saved.get("wind", 0), saved.get("wind_direction", 1))
    return arena, Learner.restore(saved.get("agent"))
