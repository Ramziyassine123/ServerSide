# Firebase Token Cleanup Script
# Run this in ServerSide directory: python cleanup_firebase_tokens.py

import os
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ServerSide.settings')
django.setup()

from push.models import FCMToken


def cleanup_invalid_tokens():
    """Remove invalid Firebase tokens"""
    print("Cleaning up Firebase tokens...")

    # Remove test tokens
    test_tokens = FCMToken.objects.filter(token__startswith='test_token_')
    test_count = test_tokens.count()
    test_tokens.delete()
    print(f"Deleted {test_count} test tokens")

    # Remove fake tokens
    fake_tokens = FCMToken.objects.filter(token__startswith='faketoken_')
    fake_count = fake_tokens.count()
    fake_tokens.delete()
    print(f"Deleted {fake_count} fake tokens")

    # Remove tokens that are clearly invalid (too short or contain obvious test strings)
    invalid_tokens = FCMToken.objects.filter(token__contains='enhanced_test')
    invalid_count = invalid_tokens.count()
    invalid_tokens.delete()
    print(f"Deleted {invalid_count} invalid test tokens")

    # Keep only real FCM tokens (usually longer than 100 characters)
    very_short_tokens = FCMToken.objects.exclude(token__startswith='test_').exclude(token__startswith='fake').filter(
        token__length__lt=50)
    short_count = very_short_tokens.count()
    very_short_tokens.delete()
    print(f"Deleted {short_count} suspiciously short tokens")

    # Show remaining tokens
    remaining = FCMToken.objects.all()
    print(f"\nRemaining tokens: {remaining.count()}")

    for token in remaining:
        print(f"Token {token.id}: {token.token[:30]}... (length: {len(token.token)})")


if __name__ == "__main__":
    cleanup_invalid_tokens()
