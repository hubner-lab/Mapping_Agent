#!/usr/bin/env python3
"""SessionStart, SubagentStart and PreCompact: hand Claude the current state of the project, so it never works from
memory. Never fails a session: without a project it says how to start one."""
import json
import os
import subprocess
import sys

HOME = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def board():
    try:
        r = subprocess.run([os.path.join(HOME, 'mapa'), 'status', '--brief'], capture_output=True, text=True, timeout=25)
        return (r.stdout or r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return f'status not available: {e}'


def main():
    try:
        event = json.load(sys.stdin).get('hook_event_name', 'SessionStart')
    except ValueError:
        event = 'SessionStart'
    where = 'the Linux server' if sys.platform == 'linux' else 'NOT the Linux server: steps cannot run here, give the user commands to paste'
    text = board()
    if event == 'PreCompact':
        print('Keep in the summary: project folder, call sets, decisions the user made (thresholds, dropped samples) with the '
              'reasons, and what is running. Do not carry step results over: they are re-read from "mapa status".\n' + text)
        return
    out = {'hookSpecificOutput': {'hookEventName': event, 'additionalContext': f'Mapping pipeline: {HOME}/mapa. This computer is {where}.\n{text}'}}
    if event == 'SessionStart':
        out['systemMessage'] = 'Mapping Agent\n' + text
    print(json.dumps(out))


if __name__ == '__main__':
    main()
