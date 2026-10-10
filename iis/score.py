"""Compute IIS with scope weights, reference caps and EXEC gating."""
WEIGHTS = {'S1':1, 'S2':2, 'S3':3}
RESULT = {'W':1.0, 'P':0.5, 'F':0.0}


def score(evaluation, reference, executable=True):
    if not executable:
        return 0.0
    denominator = sum(WEIGHTS[s] for s in reference.values())
    numerator = 0.0
    for category, scope in reference.items():
        e = evaluation.get(category, {})
        if e.get('applicable') == 'Y' and e.get('scope') in WEIGHTS and e.get('result') is not None:
            value = RESULT[e['result']] if e['result'] in RESULT else float(e['result'])
            if not 0 <= value <= 1:
                raise ValueError('Result value must be between zero and one')
            numerator += min(WEIGHTS[scope], WEIGHTS[e['scope']])*value
    return 100*numerator/denominator if denominator else 0.0
