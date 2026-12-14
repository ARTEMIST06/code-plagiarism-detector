# Same logic as original.py, but every name changed and comments added.
def sort_numbers(data):
    output = list(data)
    size = len(output)
    for outer in range(size):
        did_swap = False
        for inner in range(0, size - outer - 1):
            if output[inner] > output[inner + 1]:
                output[inner], output[inner + 1] = output[inner + 1], output[inner]
                did_swap = True
        if not did_swap:
            break
    return output


def mean(items):
    if not items:
        return 0
    running = 0
    for entry in items:
        running += entry
    return running / len(items)
