from jarvis.config.constants import get_random_greeting, get_greeting_pool, _MESSAGE_DECK

# Clear any previous deck state for testing
_MESSAGE_DECK._unplayed.clear()

pool = get_greeting_pool("morning", include_secrets=True)
total_messages = len(pool)
print(f"Total messages in morning pool (with secrets): {total_messages}")

# Draw total_messages times (1 full cycle)
cycle_1 = [get_random_greeting("morning", include_secrets=True, nickname="Aamir") for _ in range(total_messages)]
unique_cycle_1 = set(cycle_1)

print(f"Drawn {len(cycle_1)} messages in Cycle 1.")
print(f"Unique messages in Cycle 1: {len(unique_cycle_1)}")
assert len(cycle_1) == len(unique_cycle_1), "Repeats detected within cycle 1!"

print("Cycle 1 completed with ZERO REPEATS!")

# Draw another cycle (reshuffle)
cycle_2 = [get_random_greeting("morning", include_secrets=True, nickname="Aamir") for _ in range(total_messages)]
unique_cycle_2 = set(cycle_2)

print(f"Drawn {len(cycle_2)} messages in Cycle 2.")
print(f"Unique messages in Cycle 2: {len(unique_cycle_2)}")
assert len(cycle_2) == len(unique_cycle_2), "Repeats detected within cycle 2!"

print("Cycle 2 completed with ZERO REPEATS!")
