"""Bounded dependency scheduler; only ready read-only branches execute concurrently."""
from concurrent.futures import ThreadPoolExecutor, wait
from time import monotonic, perf_counter

from agentdesk.orchestration.schemas import Plan, TaskResult, dependencies
from agentdesk.orchestration.workers import WORKERS, result

MAX_WORKERS = 4
READ_TIMEOUT_SECONDS = 12.0


def _invoke(task, kwargs):
    start = perf_counter()
    try:
        outcome = WORKERS[task.kind](task, **kwargs)
    except TimeoutError:
        outcome = result(task, "timeout", f"{task.kind} worker timed out.")
    except Exception:
        # Never expose model credentials, raw provider responses or database errors.
        outcome = result(task, "error", f"{task.kind} worker could not produce verified results.")
    outcome.duration_ms = round((perf_counter() - start) * 1000)
    return outcome


def execute(plan: Plan, *, tools, router, store, context_id=None,
            previous: dict[str, TaskResult] | None = None, timeout=READ_TIMEOUT_SECONDS):
    if timeout <= 0:
        raise ValueError("Timeout must be positive")
    results = dict(previous or {})
    # A resumed run keeps finished work; reconsider only branches blocked by selection.
    for task_id in list(results):
        if results[task_id].status == "blocked":
            del results[task_id]
    pending = {t.id: t for t in plan.tasks if t.id not in results}
    deadline = monotonic() + timeout
    while pending:
        ready = []
        for task in list(pending.values()):
            deps = dependencies(task)
            if not all(dep in results for dep in deps):
                continue
            if any(results[dep].status != "success" for dep in deps):
                results[task.id] = result(task, "blocked", "Waiting for a verified purchase.")
                pending.pop(task.id)
            else:
                ready.append(task)
        if not ready:
            if pending:
                # Typed graph only permits lookup dependencies; defensive guard.
                for task in pending.values():
                    results[task.id] = result(task, "blocked", "Unresolved dependency.")
            break
        kwargs = dict(tools=tools, router=router, store=store, context_id=context_id, results=dict(results))
        reads = [t for t in ready if t.kind != "support"]
        if reads and deadline <= monotonic():
            for task in reads:
                results[task.id] = result(task, "timeout", "Read deadline exhausted before dispatch.")
        elif reads:
            pool = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="agentdesk-plan")
            futures = {pool.submit(_invoke, task, kwargs): task for task in reads}
            done, remaining = wait(futures, timeout=max(0, deadline-monotonic()))
            for future in done:
                results[futures[future].id] = future.result()
            for future in remaining:
                task = futures[future]
                future.cancel()
                results[task.id] = result(task, "timeout", f"{task.kind} worker exceeded the read deadline.")
            pool.shutdown(wait=False, cancel_futures=True)
        # Draft storage is not run in cancellable threads. Provider calls and SQLite
        # have their own timeouts; only explicit confirmation creates a ticket.
        for task in ready:
            if task.kind == "support":
                results[task.id] = _invoke(task, kwargs)
            pending.pop(task.id)
    return results
