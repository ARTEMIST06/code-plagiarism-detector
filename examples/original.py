def bubble_sort(values):
    result = list(values)
    n = len(result)
    for i in range(n):
        swapped = False
        for j in range(0, n - i - 1):
            if result[j] > result[j + 1]:
                result[j], result[j + 1] = result[j + 1], result[j]
                swapped = True
        if not swapped:
            break
    return result


def average(numbers):
    if not numbers:
        return 0
    total = 0
    for value in numbers:
        total += value
    return total / len(numbers)
