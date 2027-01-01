import { ScenarioFactory } from '../common';
import { scenario01 } from './s01';
import { scenario02 } from './s02';
import { scenario03 } from './s03';
import { scenario04 } from './s04';
import { scenario05 } from './s05';
import { scenario06 } from './s06';
import { scenario07 } from './s07';
import { scenario08 } from './s08';
import { scenario09 } from './s09';
import { scenario10 } from './s10';
import { scenarioFinal } from './final';

export const SCENARIOS: Record<string, ScenarioFactory> = {
  1: scenario01,
  2: scenario02,
  3: scenario03,
  4: scenario04,
  5: scenario05,
  6: scenario06,
  7: scenario07,
  8: scenario08,
  9: scenario09,
  10: scenario10,
  final: scenarioFinal,
};
