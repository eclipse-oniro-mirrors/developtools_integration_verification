#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import json
import subprocess
import argparse
import shlex


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def find_source_root():
    current = os.path.dirname(os.path.abspath(__file__))
    for _ in range(10):
        if os.path.isfile(os.path.join(current, ".gn")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    print("[ERROR] Cannot find source root (.gn not found)")
    sys.exit(1)


def read_json(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"[ERROR] File not found: {path}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"[ERROR] Invalid JSON in {path}: {e}")
        sys.exit(1)


def get_file_extension(filename):
    if '.' in filename:
        return filename.split(".")[-1].lower()
    return None


FILE_TYPE_MAP = {
    'h': 'h_file', 'hh': 'h_file', 'hpp': 'h_file', 'in': 'h_file',
    'tcc': 'h_file', 'ipp': 'h_file', 'glsl': 'h_file', 'h++': 'h_file',
    'i': 'h_file', 'icc': 'h_file', 'impl': 'h_file', 'inl': 'h_file',
    'ixx': 'h_file', 'mpp': 'h_file', 'mxx': 'h_file', 'pch': 'h_file',
    'template': 'h_file', 'tpp': 'h_file', 'wgsl': 'h_file',
    'c': 'c_file', 'cpp': 'c_file', 'cc': 'c_file', 'cxx': 'c_file',
    'js': 'c_file', 'ets': 'c_file',
    'gn': 'gn_file',
    'gni': 'gn_file',
}

FILE_OPERATIONS = {
    "added": lambda x: x,
    "rename": lambda x: [item for pair in x for item in pair],
    "modified": lambda x: x,
    "deleted": lambda x: x,
}


def process_changes(source_root):
    change_info_path = os.path.join(source_root, "change_info.json")
    print("=" * 70)
    print("[Step 1] Reading change_info.json")
    print(f"  path: {change_info_path}")

    change_info = read_json(change_info_path)
    if not change_info:
        print("[WARN] change_info.json is empty, no changes to process")

    bundles = []
    modified_files = {
        "h_file": [], "c_file": [], "gn_file": [],
        "other_file": [], "gn_module": []
    }

    for key, value in change_info.items():
        bundles.append(key)
        changed_files = value.get("changed_file_list", {})
        for operation, processor in FILE_OPERATIONS.items():
            if operation not in changed_files:
                continue
            for modified_file in processor(changed_files[operation]):
                ext = get_file_extension(modified_file)
                category = FILE_TYPE_MAP.get(ext, 'other_file')
                gn_path = "//" + os.path.join(key, modified_file)
                modified_files[category].append(gn_path)

    print(f"  bundles ({len(bundles)}):")
    for b in bundles:
        print(f"    - {b}")
    print(f"  file classification:")
    for cat, files in modified_files.items():
        print(f"    {cat}: {len(files)}")
        for f in files:
            print(f"      {f}")

    write_path = os.path.join(source_root, "modify_files.json")
    with open(write_path, 'w') as f:
        json.dump(modified_files, f, indent=4)

    print(f"\n[Step 2] Wrote modify_files.json")
    print(f"  path: {write_path}")

    return bundles


def select_config(source_root, bundles):
    config_path = os.path.join(SCRIPT_DIR, "precise_build_tdd_config_v2.json")
    print(f"\n[Step 3] Config selection")
    print(f"  base config: {config_path}")

    config = read_json(config_path)

    has_arkui = any("arkui" in b for b in bundles)
    always_exclude = config.get("exclude_parent_targets", [])
    no_arkui_exclude = config.get("exclude_parent_targets_no_arkui", [])

    if has_arkui:
        print(f"  PR involves arkui -> use base exclude only ({len(always_exclude)} targets)")
        final_exclude = always_exclude
    else:
        print(f"  PR does NOT involve arkui -> merge base + no_arkui exclude")
        print(f"    adding: {no_arkui_exclude}")
        final_exclude = list(always_exclude) + list(no_arkui_exclude)

    runtime_config = dict(config)
    runtime_config["exclude_parent_targets"] = final_exclude
    runtime_config.pop("exclude_parent_targets_no_arkui", None)

    runtime_config_path = os.path.join(source_root, "precise_build_runtime_config.json")
    with open(runtime_config_path, 'w') as f:
        json.dump(runtime_config, f, indent=4)

    rel_path = os.path.relpath(runtime_config_path, source_root)
    print(f"  runtime config: {runtime_config_path}")
    print(f"  final exclude_parent_targets ({len(final_exclude)}):")
    for t in final_exclude:
        print(f"    - {t}")

    return rel_path


def build_command(shell_script, shell_args, runtime_config_rel):
    command = [shell_script] + shell_args

    old_config = None
    for c in command:
        if c.startswith("ohos_precise_config="):
            old_config = c
            break

    new_config_arg = f"ohos_precise_config={runtime_config_rel}"
    if old_config:
        command = [new_config_arg if c == old_config else c for c in command]
    else:
        command.extend(["--gn-args", new_config_arg])

    has_precise_flag = any(c == "ohos_module_precise_build=true" for c in command)
    if not has_precise_flag:
        command.extend(["--gn-args", "ohos_module_precise_build=true"])

    command.extend(["--build-target", "precise_module_build"])
    return command


def execute_build_command(command, use_shell=False):
    print(f"\n[Step 4] Executing build")
    print(f"  command: {' '.join(command)}")
    print("-" * 70)

    process = subprocess.Popen(
        command,
        shell=use_shell,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT
    )

    while True:
        output = process.stdout.readline()
        if output == '' and process.poll() is not None:
            break
        if output:
            print(output.strip())

    return_code = process.poll()
    print("-" * 70)
    print(f"build finish, return code: {return_code}")
    return return_code == 0


def find_file_in_out(source_root, filename):
    out_dir = os.path.join(source_root, "out")
    if not os.path.isdir(out_dir):
        return None
    for product_dir in os.listdir(out_dir):
        candidate = os.path.join(out_dir, product_dir, filename)
        if os.path.isfile(candidate):
            return candidate
    return None


def print_results(source_root):
    print(f"\n[Step 5] Precise build results")

    result_path = find_file_in_out(source_root, "precise_build_result.txt")
    if result_path:
        print(f"  precise_build_result.txt ({result_path}):")
        with open(result_path) as f:
            content = f.read().strip()
        if content:
            targets = [t.strip() for t in content.split('\n') if t.strip()]
            print(f"  total targets: {len(targets)}")
            for i, t in enumerate(targets, 1):
                print(f"    [{i}] {t}")
        else:
            print("  (empty - no targets identified)")
    else:
        print("  [WARN] precise_build_result.txt not found in out/")

    ninja_path = find_file_in_out(source_root, "precise_targets.txt")
    if ninja_path:
        print(f"\n  precise_targets.txt ({ninja_path}):")
        with open(ninja_path) as f:
            print(f"  {f.read().strip()}")

    log_path = find_file_in_out(source_root, "precise_build_log.txt")
    if log_path:
        print(f"\n  precise_build_log.txt ({log_path}):")
        try:
            with open(log_path) as f:
                lines = f.readlines()
            ok_lines = [l.strip() for l in lines if "[INFO] OK:" in l]
            deep_lines = [l.strip() for l in lines if "Deep search" in l]
            over_depth = [l.strip() for l in lines if "Over Depth:" in l]
            print(f"  log total lines: {len(lines)}")
            print(f"  deep search entries: {len(deep_lines)}")
            for d in deep_lines:
                print(f"    {d.split(']')[-1].strip()}")
            print(f"  OK targets: {len(ok_lines)}")
            for o in ok_lines:
                print(f"    {o.split('OK:')[-1].strip()}")
            print(f"  over depth (filtered): {len(over_depth)}")
        except Exception as e:
            print(f"  [WARN] Failed to parse log: {e}")


def main():
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        add_help=False
    )
    parser.add_argument('-h', '--help', action='help', default=argparse.SUPPRESS,
                        help='display help information and exit')
    parser.add_argument('-s', '--script', required=True,
                        help='the path to the shell script to be executed')
    parser.add_argument('--use-shell', action='store_true',
                        help='execute commands using the shell')
    parser.add_argument('shell_args', nargs=argparse.REMAINDER,
                        help='parameters passed to the shell script (after --)')

    args = parser.parse_args()

    source_root = find_source_root()
    print(f"source root: {source_root}")

    bundles = process_changes(source_root)
    runtime_config_rel = select_config(source_root, bundles)

    shell_args = []
    if args.shell_args:
        try:
            sep_index = args.shell_args.index("--")
            shell_args = args.shell_args[sep_index + 1:]
        except ValueError:
            shell_args = args.shell_args

    command = build_command(args.script, shell_args, runtime_config_rel)
    success = execute_build_command(command, use_shell=args.use_shell)

    print_results(source_root)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
