"""Дерекқор: жазу primary серверіне, ашық оқу standby серверінен."""
import os

import psycopg
from flask import g
from psycopg.rows import dict_row

PRIMARY_URL = os.getenv("PRIMARY_DB_URL") or os.getenv("WRITE_DB_URL", "")
STANDBY_URL = os.getenv("STANDBY_DB_URL") or os.getenv("READ_DB_URL") or PRIMARY_URL


def connect(url):
    return psycopg.connect(url, autocommit=True, row_factory=dict_row, connect_timeout=3)


def _connection(name, url):
    key = f"db_{name}"
    conn = g.get(key)
    if conn is None:
        conn = connect(url)
        setattr(g, key, conn)
    return conn


def _run(conn, sql, params):
    cursor = conn.execute(sql, params)
    return cursor.fetchall() if cursor.description else []


def primary(sql, params=None):
    """INSERT / UPDATE / DELETE және маңызды оқулар."""
    return _run(_connection("primary", PRIMARY_URL), sql, params)


def standby(sql, params=None):
    """Тек standby (қайта бағыттаусыз) — health тексеруіне."""
    return _run(_connection("standby", STANDBY_URL), sql, params)


def read(sql, params=None):
    """Ашық SELECT: standby-ден, ол істемесе primary-ден (сайт тоқтамауы үшін)."""
    if not g.get("standby_down"):
        try:
            rows = standby(sql, params)
            g.setdefault("read_source", "standby")
            return rows
        except psycopg.OperationalError:
            g.standby_down = True
    g.read_source = "primary"
    return primary(sql, params)


def first(rows):
    return rows[0] if rows else None


def close(_error=None):
    for key in ("db_primary", "db_standby"):
        conn = g.pop(key, None)
        if conn is not None:
            conn.close()
