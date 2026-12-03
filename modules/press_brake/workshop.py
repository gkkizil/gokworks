"""Workshop bend-table row for a press-brake step (K1), without Qt."""

from shared import bend_table


def step_row(plan, step, settings, *, rows=None):
    """Measured row for the part's material and thickness, the step's V and punch tip R."""
    if rows is None:
        rows = bend_table.load(settings) if settings is not None else ()
    die = plan.tool(step.die)
    channel = next((c for c in die.channels if c.id == step.channel), None)
    if channel is None:
        return None
    punch = plan.tool(step.punch)
    return bend_table.lookup(rows, plan.part.material, plan.part.thickness, channel.opening, punch.tip_radius)


def describe(row, part):
    if row is None:
        return bend_table.general_band_note(part.material, part.thickness)
    return row.describe()
