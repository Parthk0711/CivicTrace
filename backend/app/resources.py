from threading import BoundedSemaphore

# One memory-heavy operation at a time keeps a single small worker predictable.
heavy_work = BoundedSemaphore(1)
