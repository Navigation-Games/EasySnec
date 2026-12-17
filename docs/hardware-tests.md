# Hardware test checklist

Manual checks to run with a real SPORTident reader and cards before a release, or after changing grading or the UI. Takes about 20 minutes.

## Setup

- Canonical Animal-O courses. In the app, enable both **10-checkpoint Animal-O** and **5-checkpoint Animal-O**.
- At least one control (or a second reader) to punch with, and a card you can clear.
- Notation: `Clear - Start - 35 - 37 - Finish` means punch those in that order. Then put the card on the reader and download.

Courses (control codes in order):

| 10-checkpoint | | 5-checkpoint | |
|---|---|---|---|
| Frog | 32 40 39 38 35 34 36 37 31 33 | Lion | 31 33 36 38 39 |
| Octopus | 34 36 39 40 32 33 37 38 31 35 | Dog | 33 32 40 38 34 |
| Penguin | 38 39 32 34 35 36 37 33 31 40 | Bee | 35 37 38 40 33 |
| Sheep | 40 36 34 31 32 33 35 37 38 39 | Bird | 36 34 31 38 37 |
| | | Elephant | 37 34 31 40 39 |
| | | Crab | 39 31 32 35 37 |

## Grading

Checkpoint numbers on screen are positions in the course (1, 2, 3...), not control codes.

| # | Punch | Expect |
|---|---|---|
| 1 | Clear - Start - 35 - 37 - 38 - 40 - 33 - Finish | Happy face, **Bee**, a time. |
| 2 | Clear - Start - 35 - 37 - 38 - 33 - Finish | Bee, "Missed 4". |
| 3 | Clear - Start - 35 - 38 - 37 - 40 - 33 - Finish | Bee, sad face, "All found, but wrong order" with 1 - 3 - 2 - 4 - 5 and the 3 in red. |
| 4 | Clear - Start - 32 - 40 - 39 - 38 - 35 - 34 - 36 - 37 - 31 - 33 - Finish | Happy face, **Frog** (a 10-checkpoint course), a time. |
| 5 | Clear - Start - 31 - 33 - 36 - 38 - 39 - Finish | Happy face, **Lion**. |
| 6 | Clear - Start - Finish | Sad face, every checkpoint missed. No crash. |

Extra and repeated punches (these need the "extra punches" grading change):

| # | Punch | Expect |
|---|---|---|
| 7 | Clear - Start - 35 - 37 - **34** - 38 - 40 - 33 - Finish | Happy, Bee. The extra 34 doesn't matter. |
| 8 | Clear - Start - **40** - 35 - 37 - 38 - 40 - 33 - **32** - Finish | Happy, Bee. Extras before, inside and after. |
| 9 | Clear - Start - 35 - 37 - **37** - 38 - 40 - 33 - Finish | Happy, Bee. Double punch. |
| 10 | Clear - Start - 35 - 37 - 38 - 37 - 40 - 33 - Finish | Happy, Bee. Went back to an earlier control. |

## Start, finish and clocks

| # | Punch | Expect today |
|---|---|---|
| 11 | Clear - 35 - 37 - 38 - 40 - 33 - Finish (no Start) | "Missed the start", no time (confirmed Dec 16). **To revisit:** the course was done right, so it should probably be happy, with only the time missing. |
| 12 | Clear - Start - 35 - 37 - 38 - 40 - 33 (no Finish) | Same, with "Missed the finish" (confirmed Dec 16). |
| 13 | A control whose clock is minutes off, so a punch time is before Start | Note what the child sees. Not decided yet. Not tested Dec 16: no controls with drifted clocks available. |
| 14 | A second run on the same card without clearing it | Known not handled: the old run is still on the card. Dec 16 (a different course, no second Start): only the second course was reported. If both runs are complete, the shorter course wins, which may be the old one. |

## App behavior

| # | Do | Expect |
|---|---|---|
| 15 | Before any card is read, click the course-set buttons | No error, nothing breaks. |
| 16 | Read a card, then switch course sets | The result regrades. With only the 5s enabled, a Frog run isn't graded as Frog. |
| 17 | Use the "Change course to" dropdown on a result | The result regrades against the chosen course. |
| 18 | Resize the window from 640 x 480 to full screen, on the start screen and a result | Text readable at every size, nothing cut off. |
| 19 | Unplug the reader, plug it back in | Note what the app shows and whether it recovers. |
| 20 | Read two cards in a row | Each result replaces the last. Sound matches the face. |

## Not possible yet

- **Score-O**: the app always grades as Animal-O. Add checks here once Score-O is in.
- **Mac, Linux**: scaling, fonts and reader connection haven't been tested.
