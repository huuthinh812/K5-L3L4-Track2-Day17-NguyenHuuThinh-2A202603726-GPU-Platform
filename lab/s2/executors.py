"""Section 2 · ways to run N tasks.  YOU EDIT THIS FILE.

Every runner takes the same arguments and returns the list of results in task order:
    run_xxx(fn, tasks, n) -> list
where `tasks` is a list of tuples of ints and `fn(*task)` does one unit of work.

The process runner uses spawn and the async runner is for IO work.
"""
from __future__ import annotations

import asyncio
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial


def run_sequential(fn, tasks, n=1):
    return [fn(*t) for t in tasks]


def run_threads(fn, tasks, n):
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(lambda t: fn(*t), tasks))


def _call_task(fn, args):
    return fn(*args)


def run_processes(fn, tasks, n):
    with ProcessPoolExecutor(max_workers=n, mp_context=mp.get_context("spawn")) as ex:
        return list(ex.map(partial(_call_task, fn), tasks))


async def run_async(afn, tasks, n):
    """Run `afn(*task)` coroutines with at most n in flight. Return results in task order."""
    if n < 1:
        raise ValueError("n must be at least 1")
    permits = asyncio.Semaphore(n)

    async def call(args):
        async with permits:
            return await afn(*args)

    async with asyncio.TaskGroup() as group:
        scheduled = [group.create_task(call(args)) for args in tasks]
    return [task.result() for task in scheduled]


RUNNERS = {"sequential": run_sequential, "threads": run_threads, "processes": run_processes}
