from jarvis.config.constants import (
    get_user_nickname,
    format_with_nickname,
    get_greeting_pool,
    get_farewell_pool,
)

print("User Nickname:", get_user_nickname())

normal_morning = get_greeting_pool("morning", include_secrets=False)
secret_morning = get_greeting_pool("morning", include_secrets=True)

print("Normal Morning Pool Size:", len(normal_morning))
print("Secret Morning Pool Size:", len(secret_morning))

print("Sample Secret Morning Greeting:", format_with_nickname(secret_morning[-len(secret_morning)+len(normal_morning)-1]))

normal_farewell = get_farewell_pool(include_secrets=False)
secret_farewell = get_farewell_pool(include_secrets=True)
print("Normal Farewell Pool Size:", len(normal_farewell))
print("Secret Farewell Pool Size:", len(secret_farewell))
