# ServerSide/cleanup_test_data.py
import os
import django
from push.models import FCMToken


os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ServerSide.settings')
django.setup()


# Clean up test tokens
deleted_count = FCMToken.objects.filter(token__startswith='test_token_').delete()[0]
print(f"Deleted {deleted_count} test tokens")

# Keep only last 10 real tokens
real_tokens = FCMToken.objects.exclude(token__startswith='test_token_').order_by('-created_at')
if real_tokens.count() > 10:
    keep_ids = list(real_tokens[:10].values_list('id', flat=True))
    old_tokens = FCMToken.objects.exclude(id__in=keep_ids).exclude(token__startswith='test_token_')
    deleted_real = old_tokens.delete()[0]
    print(f"Deleted {deleted_real} old real tokens")
