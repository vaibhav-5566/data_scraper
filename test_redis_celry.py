import redis
from celery import Celery

# Test Redis connection
r = redis.Redis(host='localhost', port=6379, db=0)
print(f"Redis ping: {r.ping()}")

# Test Celery
app = Celery('test', broker='redis://localhost:6379/0')

@app.task
def add(x, y):
    return x + y

# Send task
result = add.delay(4, 4)
print(f"Task sent: {result.id}")