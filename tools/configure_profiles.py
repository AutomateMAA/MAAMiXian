"""Create independent MFAAvalonia task configurations without losing local settings."""

import json
from pathlib import Path
import sys


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def configure(root):
    interface = read_json(root / "interface.json", {})
    instances = root / "config/instances"
    instances.mkdir(parents=True, exist_ok=True)
    daily_file = instances / "default.json"
    mini_file = instances / "minigames.json"
    daily = read_json(daily_file, {})
    original = json.dumps(daily, sort_keys=True)
    if not daily.get("InstanceName") or daily["InstanceName"] in {"配置 1", "配置1"}:
        daily["InstanceName"] = "日常任务"
    daily.setdefault("Resource", "Official")
    daily.setdefault("CurrentControllerName", "MuMu")
    original_items = daily.get("TaskItems", [])
    original_queue = daily.get("CurrentTasks", [])
    mini_names = {task["name"] for task in interface["task"] if "Minigames" in task.get("resource", [])}
    daily["TaskItems"] = [task for task in original_items if task["name"] not in mini_names]
    daily["CurrentTasks"] = [
        task for task in original_queue if task.split("<|||>", 1)[0] not in mini_names
    ]
    if not daily_file.exists():
        daily["TaskItems"] = [
            task_item(task) for task in interface["task"] if task["name"] not in mini_names
        ]
        daily["CurrentTasks"] = [
            f"{task['name']}<|||>{task['entry']}" for task in daily["TaskItems"]
        ]
    if not mini_file.exists():
        mini = {key: daily[key] for key in (
            "AdbDevice", "CurrentControllerName", "CurrentController", "UseFingerprintMatching",
        ) if key in daily}
        mini.update(InstanceName="各种小游戏", Resource="Minigames", ResourceOptionItems={})
        saved_items = {task["name"]: task for task in original_items if task["name"] in mini_names}
        for task in interface["task"]:
            if task["name"] not in mini_names or task["name"] in saved_items:
                continue
            saved_items[task["name"]] = task_item(task)
        mini["TaskItems"] = list(saved_items.values())
        mini["CurrentTasks"] = [
            f"{task['name']}<|||>{task['entry']}" for task in mini["TaskItems"]
        ]
        write_json(mini_file, mini)
    if original != json.dumps(daily, sort_keys=True):
        write_json(daily_file, daily)


def task_item(task):
    return {
        **task, "default_check": False,
        "option": [{"name": name, "index": 0} for name in task.get("option", [])],
    }


if __name__ == "__main__":
    configure(Path(sys.argv[1]).resolve())
