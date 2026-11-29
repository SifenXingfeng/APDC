"""Preserve country history around the generated election calendar."""
from cw import parse, patches


MARKER = '# APDC parliament election calendar schema 1'


def detach_opening_calendar(history, parties):
    before, marker, after = history.partition(MARKER)
    if not marker:
        return history, ''
    calendar = parse(after)[:len(parties)]
    assert len(calendar) == len(parties), 'Incomplete opening election calendar'
    corrections = []
    for party, clause in zip(parties, calendar):
        limit = clause.get('limit')
        politics = clause.get('set_politics')
        assert (clause.key == 'if' and limit and limit.val('has_government') == party
                and politics and politics.get('last_election')
                and politics.get('election_frequency') and politics.get('elections_allowed')), party
        ruling_party = politics.get('ruling_party')
        assert ruling_party, party
        if ruling_party.value != party:
            corrections.append((ruling_party.value_start, ruling_party.value_end, party))
    end = calendar[-1].end
    return before + after[end:], marker + patches(after[:end], corrections)
