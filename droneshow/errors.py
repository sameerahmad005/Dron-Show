# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Exception hierarchy. Each error maps to a distinct CLI exit code."""


class DroneShowError(Exception):
    exit_code = 1


class ConfigError(DroneShowError, ValueError):
    exit_code = 2


class PhotoError(DroneShowError):
    exit_code = 2


class AudioError(DroneShowError):
    exit_code = 5


class ExportError(DroneShowError):
    exit_code = 4


class IntegrityError(DroneShowError):
    exit_code = 3

    def __init__(self, message: str, missing=(), corrupted=()):
        super().__init__(message)
        self.missing = list(missing)
        self.corrupted = list(corrupted)
