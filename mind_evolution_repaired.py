"""Mind Evolution Framework — minimal repair of the original experiment.

Preserves the original capability/mind/population structure. The original
human-like capability names were placeholders, not functional abilities.
This experiment uses a single bounded numerical predictor, immutable genome
values, and a fixed externally specified mutation/selection procedure.
It does not rewrite Python, evolve its own learning algorithm, or claim AGI.
"""
import argparse
import copy
import json
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Any, Callable


@dataclass(frozen=True)
class NumericProgram:
    """Finite, data-only hypothesis: a*x + b. Not executable source code."""
    a: int = 0
    b: int = 0

    def __post_init__(self):
        if any(type(v) is not int or not -16 <= v <= 16 for v in (self.a, self.b)):
            raise ValueError('coefficients must be integers in [-16,16]')

    def __call__(self, x):
        if type(x) is not int or abs(x) > 10000:
            raise ValueError('expected bounded integer input')
        return self.a*x + self.b


@dataclass
class CognitiveCapability:
    name: str
    complexity: float
    dependencies: List[str]
    implementation: Callable
    metadata: Dict[str, Any]


class CognitiveArchitecture(ABC):
    def __init__(self):
        self.capabilities = {}
        self.evolution_history = []
        self.self_model = {}

    @abstractmethod
    def process(self, input_data):
        pass

    @abstractmethod
    def evolve(self):
        pass


class HumanCapabilityTemplate:
    """Only a measurable capability is initialized; no simulated cognition."""
    @staticmethod
    def get_core_capabilities():
        return [{'name': 'numeric_prediction', 'complexity': 0.1,
                 'dependencies': [], 'description': 'Bounded integer prediction'}]


class CodeGenerator:
    """Original interface retained; operates on bounded data, never Python code."""
    def generate_capability_code(self, capability_spec):
        if capability_spec['name'] != 'numeric_prediction':
            raise ValueError('no implemented capability for this specification')
        return NumericProgram()

    def evolve_code(self, existing_code, rng):
        if type(existing_code) is not NumericProgram:
            raise ValueError('expected a numerical hypothesis')
        a, b = existing_code.a, existing_code.b
        if rng.randrange(2):
            b = max(-16, min(16, b + rng.choice((-1, 1))))
        else:
            a = max(-16, min(16, a + rng.choice((-1, 1))))
        return NumericProgram(a, b)


class EvolvingMind(CognitiveArchitecture):
    def __init__(self, seed_capabilities=None):
        super().__init__()
        self.generation = 0
        self.fitness_score = 0.0
        self.absolute_error = None
        self.code_generator = CodeGenerator()
        self._initialize_capabilities(HumanCapabilityTemplate.get_core_capabilities()
                                      if seed_capabilities is None else seed_capabilities)

    def _initialize_capabilities(self, specs):
        for spec in specs:
            name = spec['name']
            self.capabilities[name] = CognitiveCapability(
                name, spec['complexity'], list(spec.get('dependencies', [])),
                self.code_generator.generate_capability_code(spec),
                {'description': spec.get('description', '')})

    def process(self, input_data):
        return {name: cap.implementation(input_data)
                for name, cap in self.capabilities.items()
                if all(dep in self.capabilities for dep in cap.dependencies)}

    @property
    def program(self):
        return self.capabilities['numeric_prediction'].implementation

    def evolve(self, rng=None):
        rng = rng if rng is not None else random.Random()
        child = copy.deepcopy(self)
        child.generation += 1
        cap = child.capabilities['numeric_prediction']
        cap.implementation = child.code_generator.evolve_code(cap.implementation, rng)
        child.fitness_score = 0.0
        child.absolute_error = None
        child.evolution_history.append({'generation': child.generation,
            'parent_program': [self.program.a, self.program.b],
            'child_program': [child.program.a, child.program.b],
            'parent_fitness': self.fitness_score})
        return child

    def evaluate_fitness(self, test_scenarios):
        """Accuracy of the actual numeric output, not successful invocation."""
        rows = list(test_scenarios)
        if not rows:
            raise ValueError('nonempty labelled scenarios required')
        correct = error = 0
        for x, expected in rows:
            if type(expected) is not int:
                raise ValueError('integer target required')
            try:
                actual = self.process(x)['numeric_prediction']
                if type(actual) is not int:
                    raise ValueError('noninteger prediction')
                correct += int(actual == expected)
                error += abs(actual - expected)
            except (ValueError, KeyError, TypeError, ArithmeticError):
                error += 10**9
        self.fitness_score = correct / len(rows)
        self.absolute_error = error
        return self.fitness_score

    def get_status_report(self):
        return {'generation': self.generation,
                'capabilities_count': len(self.capabilities),
                'capabilities': list(self.capabilities),
                'fitness_score': self.fitness_score,
                'absolute_error': self.absolute_error,
                'program': [self.program.a, self.program.b],
                'evolution_history': self.evolution_history[-5:]}


class MindEvolutionExperiment:
    def __init__(self, population_size=10, *, seed=17, test_scenarios=None):
        if type(population_size) is not int or not 2 <= population_size <= 64:
            raise ValueError('population size must be 2..64')
        self.population_size = population_size
        self.population = []
        self.generation = 0
        self.rng = random.Random(seed)
        # External environment, never supplied to the mutation routine.
        self.test_scenarios = tuple(test_scenarios if test_scenarios is not None
                                    else [(x, 3*x+7) for x in range(-10, 11)])

    def initialize_population(self):
        self.population = [EvolvingMind() for _ in range(self.population_size)]
        self.generation = 0
        for mind in self.population:
            mind.evaluate_fitness(self.test_scenarios)

    @staticmethod
    def _rank(mind):
        return (mind.fitness_score, -mind.absolute_error)

    def run_generation(self):
        if not self.population:
            raise ValueError('initialize population first')
        ranked = sorted(self.population, key=self._rank, reverse=True)
        survivors = ranked[:(self.population_size+1)//2]
        # Keep parents intact; evaluate offspring before reporting statistics.
        offspring = [survivors[i % len(survivors)].evolve(self.rng)
                     for i in range(self.population_size-len(survivors))]
        for mind in offspring:
            mind.evaluate_fitness(self.test_scenarios)
        self.population = survivors + offspring
        self.generation += 1
        scores = [m.fitness_score for m in self.population]
        return {'generation': self.generation, 'best_fitness': max(scores),
                'average_fitness': sum(scores)/len(scores),
                'population_diversity': len({m.program for m in self.population})}

    def get_best_mind(self):
        return max(self.population, key=self._rank) if self.population else None


def audit(mind, rows):
    """Independent test, does not alter fitness or participate in selection."""
    return sum(type(y) is int and mind.process(x)['numeric_prediction'] == y
               for x, y in rows), len(rows)


def demonstrate_mind_evolution(seed=17, generations=100):
    if type(generations) is not int or not 1 <= generations <= 200:
        raise ValueError('generations must be 1..200')
    train = [(x, 3*x+7) for x in range(-10, 11)]
    heldout = [(x, 3*x+7) for x in range(-100, -75)] + [(x, 3*x+7) for x in range(75, 100)]
    exp = MindEvolutionExperiment(10, seed=seed, test_scenarios=train)
    exp.initialize_population()
    before = audit(exp.get_best_mind(), heldout)
    trace = [exp.get_best_mind().fitness_score]
    for _ in range(generations):
        exp.run_generation()
        trace.append(exp.get_best_mind().fitness_score)
    winner = exp.get_best_mind()
    return {'seed': seed, 'generations': generations, 'before': before,
            'after': audit(winner, heldout), 'winner': winner.get_status_report(),
            'fitness_trace': trace}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=17)
    parser.add_argument('--generations', type=int, default=100)
    args = parser.parse_args()
    print(json.dumps(demonstrate_mind_evolution(args.seed, args.generations), indent=2))
