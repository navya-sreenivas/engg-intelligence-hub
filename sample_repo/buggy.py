"""Demo module that crashes on purpose, used to try the debugger."""


def average(values):
    return sum(values) / len(values)


def report(data):
    avg = average(data)
    return f"Average: {avg}"


if __name__ == "__main__":
    print(report([]))
