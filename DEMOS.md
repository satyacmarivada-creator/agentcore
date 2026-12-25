# Demo videos

All three demos on one page. Each one was recorded on a laptop against the local agent
(`localhost:8080`), the chat UI ([agentcore-ui](https://github.com/satyacmarivada-creator/agentcore-ui)) and a local
model in Ollama (`qwen2.5:3b`). No AWS is involved. The bar at the top of each video shows the address the page was
loaded from. Waits for the model are fast-forwarded and marked on screen.

To watch them with video players, open the **[demo video site](https://satyacmarivada-creator.github.io/agentcore/)**. The animations below play on this page. Click one, or its "Watch" link, for the MP4.

## 1. Booking a pavilion (1 min)

[![Demo: finding a pavilion, checking availability, and booking it](docs/demo.gif)](docs/demo.mp4)

**[Watch (MP4, 1 min)](docs/demo.mp4)**

The resident finds a pavilion, checks that it is free, and books it. They ask to book without giving contact details.
The model tries to fill in placeholders, the code refuses, and the agent asks the resident instead. The booking is
saved only after the resident confirms the quote.

## 2. Short-term memory: conversation history (2 min)

[![Short-term memory demo](docs/memory-short-term.gif)](docs/memory-short-term.mp4)

**[Watch (MP4, 2 min)](docs/memory-short-term.mp4)**

- A quote belongs to its conversation: another resident's "yes" books nothing.
- The agent is restarted and the page reloaded. The conversation comes back and the quote is confirmed.
- The sidebar: new chat, reopen an old conversation, delete one.

## 3. Long-term memory (2 min 20 s)

[![Long-term memory demo](docs/memory-long-term.gif)](docs/memory-long-term.mp4)

**[Watch (MP4, 2 min 20 s)](docs/memory-long-term.mp4)**

- After a booking the agent offers to remember the resident's name and email, and saves them only when the resident
  agrees.
- A second booking, in a new chat, does not ask for them again.
- Two matching bookings make a "usual" booking. Then "book my usual", "what do you remember", and Forget me.

## How they were recorded

A headless browser (Playwright) drove the UI. When the small model did not finish a step, the recorder retried in
other words, and each retry is captioned in the video. The model's own mistakes are left in. More detail is in the
[README](README.md#memory-demos).
