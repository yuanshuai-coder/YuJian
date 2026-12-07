def fee_text(value):
    return f"{value:.2f}"


def fee_fields(row, *keys):
    for key in keys:
        if row.get(key) is not None:
            row[key] = fee_text(row[key])
    return row
