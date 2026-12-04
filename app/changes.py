def make_message(
    title: str,
    url: str,
    kind: str,
    previous_summary: str | None,
    summary: str,
    body_changed: bool,
) -> str | None:
    if previous_summary is None or not body_changed:
        return None
    if kind == "calendar":
        old = set(previous_summary.splitlines())
        fresh = [line for line in summary.splitlines() if line not in old]
        shown = "\n".join(fresh) if fresh else summary
    else:
        shown = summary
    return f"{title}\n{shown}\n{url}"[:4000]
