"""Explicit CSE 240 lab, project, and practice eligibility."""
import re


def exam_configuration(config):
    if not isinstance(config, dict):
        return True
    names = ' '.join(str(config.get(key, '')) for key in ('module', 'challenge'))
    if re.search(r'exam|(?:^|[ /_-])pex\d', names, re.I):
        return True
    # No enrollment/admin exception may override an assessment marker.
    for key, value in config.items():
        if 'exam' in key.lower() and value not in (None, False, 0, '', 'false', '0', 'none', 'null'):
            return True
    return False


def allowed_config(config, targets):
    if exam_configuration(config) or config.get('course_code') != 'cse240':
        return False
    module, challenge = config.get('module'), config.get('challenge')
    return isinstance(module, str) and isinstance(challenge, str) and challenge in targets.get(module, [])


MASTERY_CHALLENGES = frozenset(
    f'level-{number:02d}-{kind}-{letter}' for number in range(1, 14)
    for kind in ('warmup', 'rehearsal')
    for letter in ('abcde' if kind == 'warmup' else 'fghij')) | {
                       f'level-05-extra-{letter}' for letter in 'fghij'}


def practice_enabled(config):
    return (isinstance(config, dict) and config.get('course_code') == 'cse240'
            and ((isinstance((module := config.get('module')), str)
                  and re.fullmatch(r'mastery-prac-\d{2}-(?:warmup|rehearsal|extra)', module)
                  and config.get('challenge') in MASTERY_CHALLENGES
                  and config['challenge'].removeprefix('level-').rsplit('-', 1)[0]
                  == module.removeprefix('mastery-prac-'))
                 or (config.get('module') in ('pex20', 'pex23', 'pex30')
                     and config.get('challenge') in {f"level-{config['module'][3:]}-{n:02d}" for n in range(1, 7)}))
            and config.get('is_practice_exam') is True and config.get('examLevel') in (config['challenge'], 'exam-' + config['challenge'].removeprefix('level-'))
            and not any('exam' in key.lower() and key not in ('examLevel', 'is_practice_exam', 'practice_exam')
                        and value not in (None, False, 0, '', 'false', '0', 'none', 'null')
                        for key, value in config.items())
            and isinstance(config.get('practice_tutor'), dict)
            and config['practice_tutor'].get('enabled') is True
            and config['practice_tutor'].get('course_dir') in (('/cse/cse240-dev',) if str(config['module']).startswith('mastery-prac-')
                else ('/cse/cse240-fc26', '/cse/cse240-fb26')))


def enabled(config):
    import json
    from pathlib import Path
    try:
        targets = json.loads(Path(__file__).with_name('targets.json').read_text())
    except (OSError, ValueError):
        return False
    if practice_enabled(config):
        return True
    return (allowed_config(config, targets)
            and config.get('practice_tutor', {}).get('enabled') is True
            and isinstance(config['practice_tutor'].get('course_dir'), str)
            and re.fullmatch(r'/cse/cse240-[A-Za-z0-9-]+', config['practice_tutor']['course_dir']) is not None
            and not Path('/opt/exam_attempt_startup_id').exists())
