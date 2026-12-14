"""Neighbour moves for the time-bounded NFP search after Sparrow."""

from math import exp


def neighbour(order, preferences, rng, orientations):
    """Swap distinct parts at equal priority or change one copy's preferred angle."""
    proposal = list(order)
    preferences = preferences.copy()
    index = rng.randrange(len(order))
    part, instance = order[index]
    peers = [i for i, (other, _) in enumerate(order)
             if other.priority == part.priority and other.id != part.id]
    key = part.id, instance
    angles = [angle for angle in orientations(part) if angle != preferences.get(key)]
    if peers and (not angles or rng.random() < .5):
        other = rng.choice(peers)
        proposal[index], proposal[other] = proposal[other], proposal[index]
    elif angles:
        preferences[key] = rng.choice(angles)
    return proposal, preferences


def accept(previous, candidate, step, rng):
    """Cool uphill moves in area while preserving priority, demand and plate count."""
    if candidate <= previous:
        return True
    if candidate[:3] != previous[:3]:
        return False
    before, after = next((old, new) for old, new in zip(previous[3:], candidate[3:]) if old != new)
    increase = (after-before)/max(1., before)
    temperature = .12 * .85**step
    return rng.random() < exp(-increase/temperature)
