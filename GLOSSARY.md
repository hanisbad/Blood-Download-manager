# Blood Download Manager

BloodDM accepts downloads from browsers and manual entry, then tracks them in a queue.

## Language

**Job**

One download in the queue, including its destination and progress.

**Browser ticket**

A request for BloodDM to take responsibility for a browser download. Acceptance means the **Job** is saved, even if it still needs a destination.

**Queue admission**

The decision to keep a new **Job** or a whole batch. A manual entry can stay in memory when saving fails, while a batch or **Browser ticket** requires a successful save.

**Checkpoint**

The record of which bytes of a partial download can be reused once the file and its source are verified.

**Transfer recovery**

The choice to retry a request, restart a download, or continue from a verified **Checkpoint** after an interruption.
