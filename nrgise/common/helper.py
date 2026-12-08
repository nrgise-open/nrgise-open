from dataclasses import fields, is_dataclass
from enum import Enum
from typing import List, Mapping

import numpy as np
import pandas as pd

from nrgise.common.types import GenericMath, GenericSequence


def convert_power_to_energy(power: GenericMath, time_delta_seconds: int) -> GenericMath:
    return power * time_delta_seconds / 3600


def convert_energy_to_power(energy: GenericMath, time_delta_seconds: int) -> GenericMath:
    return energy * 3600 / time_delta_seconds


def calculate_simulation_length_in_hours(time_index: pd.DatetimeIndex) -> float:
    return (time_index[-1] - time_index[0]).total_seconds() / 60 / 60


def get_time_delta_seconds(date_time_index: pd.DatetimeIndex) -> int:
    if date_time_index.freq is not None:
        return pd.to_timedelta(date_time_index.freq).seconds  # type: ignore
    if len(date_time_index) >= 2:
        return int((date_time_index[1] - date_time_index[0]).total_seconds())
    raise ValueError("DatetimeIndex needs a `freq` attribute or length >=2 to calculate time_delta.")


def flatten_dict(d: dict, parent_key: str = '', sep: str = '.') -> dict:
    """
    Flatten a hierarchical dictionary using a recursive approach.

    Args:
        d: The dictionary to be flattened.
        parent_key: The key value of the parent in string format
        sep: The separator to be used between the parent and child keys.
    Returns:
        dict: The flattened dictionary.
    """
    flattened = {}
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            flattened.update(flatten_dict(v, new_key, sep=sep))
        else:
            flattened[new_key] = v
    return flattened


# Assisted-by: GitHub Copilot:GPT-6.1 Sol
def action_to_result(action: object, path: str) -> object:
    """Copy command fields into plain result values without interpreting them.

    Dataclasses and string-keyed mappings become dictionaries. Enums use their
    values, NumPy scalars become Python scalars, and lists/tuples become lists.
    Other leaves must be numbers, strings, booleans or None. Error paths identify
    the unsupported command field. Commands must not contain reference cycles.
    """
    if isinstance(action, Enum):
        return action_to_result(action.value, path)
    if isinstance(action, np.floating):
        return float(action)
    if isinstance(action, np.generic):
        value = action.item()
        if not isinstance(value, np.generic):
            return action_to_result(value, path)
    if action is None or isinstance(action, (str, bool, int, float)):
        return action
    if is_dataclass(action) and not isinstance(action, type):
        return {
            field.name: action_to_result(getattr(action, field.name), f'{path}.{field.name}')
            for field in fields(action)
        }
    if isinstance(action, Mapping):
        result = {}
        for key, value in action.items():
            if not isinstance(key, str):
                raise TypeError(f'{path}: action result mappings require string keys.')
            result[key] = action_to_result(value, f'{path}.{key}')
        return result
    if isinstance(action, (list, tuple)):
        return [action_to_result(value, f'{path}[{index}]') for index, value in enumerate(action)]
    raise TypeError(f'{path}: unsupported action result type {type(action).__name__}.')


def duplicate_data(data: GenericSequence, num_duplicates: int) -> GenericSequence:
    if isinstance(data, (pd.DataFrame, pd.Series)):
        return pd.concat([data] * num_duplicates, ignore_index=True)  # type: ignore
    if isinstance(data, List):
        return data * num_duplicates
    if isinstance(data, np.ndarray):
        return np.tile(data, num_duplicates)
    raise TypeError("Unsupported data type")
