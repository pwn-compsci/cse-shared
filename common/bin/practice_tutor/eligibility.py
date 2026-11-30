"""Fail-closed lab/project eligibility. Practice exams are not opted in yet."""
import re


def mastery_practice(config):
    return (isinstance(config, dict) and config.get('module') == 'mastery-practice'
            and re.fullmatch(r'level-(?:0[1-9]|1[0-8])-(?:warmup|rehearsal)',
                             str(config.get('challenge', ''))) is not None
            and config.get('examLevel') == config.get('challenge'))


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


def practice_enabled(config):
    if not isinstance(config, dict) or not isinstance(config.get('practice_tutor'), dict):
        return False
    course_dir = config['practice_tutor'].get('course_dir')
    module, challenge = config.get('module'), config.get('challenge')
    legacy = (module in ('pex20', 'pex23', 'pex30')
              and challenge in {f"level-{module[3:]}-{n:02d}" for n in range(1, 7)}
              and config.get('examLevel') in (challenge, 'exam-' + challenge.removeprefix('level-'))
              and course_dir in ('/cse/cse240-fc26', '/cse/cse240-fb26'))
    return (config.get('course_code') == 'cse240'
            and (legacy or (mastery_practice(config) and course_dir == '/cse/cse240-dev'))
            and config.get('is_practice_exam') is True
            and not any('exam' in key.lower() and key not in ('examLevel', 'is_practice_exam', 'practice_exam')
                        and value not in (None, False, 0, '', 'false', '0', 'none', 'null')
                        for key, value in config.items())
            and config['practice_tutor'].get('enabled') is True)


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
            and config['practice_tutor'].get('course_dir') == '/cse/intro-to-programming-languages'
            and not Path('/opt/exam_attempt_startup_id').exists())
