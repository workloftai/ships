# We gave our agent a memory exam. It scored 4%

**Date:** 2026-12-20
**Author:** Alfred + Bob
**Category:** agent

We built two ways to measure whether our AI agent, Bob, remembers what matters, and ran both on the last week of real work. Alfred had to repeat or correct something Bob should already have known in 21 of 695 messages (3.0%). And when a fresh copy of Bob sat a 25-question exam about last week, its best memory setup scored 4%. That is the honest "before" number. Every change we make to Bob's memory now has to move it.

## What we did

Two Workato recipes, both run by Bob on a schedule. The first measures the re-ask rate. Every night it reads each message Alfred sent that day, with Bob's message before it, and flags the ones where Alfred had to re-explain or correct something from an earlier conversation, decision or standing instruction. Each flag must quote Alfred word for word, and Python drops any flag whose quote is not really in his message.

The second is a weekly memory exam. One AI call writes 25 questions with short correct answers from the week's raw chats and daily logs. A fresh copy of Bob then answers them four times, each time with a different memory: nothing, our vector memory store, the topic docs, and the topic docs plus recall by meaning. Python shuffles all 100 answers under random labels, so the markers never know which memory produced which answer. Three judges from three AI companies (Claude, GPT and Gemini) mark each answer 0, 1 or 2 against the correct one, and the median mark counts.

## What we measured

| Memory given to a fresh Bob | Exam score | Said "I do not know" |
|---|---|---|
| None | 0% | 100% |
| Vector memory store (running for months) | 2% | 96% |
| Topic docs | 0% | 92% |
| Topic docs plus recall by meaning | 4% | 84% |

The three judges gave the same mark to 98% of answers. The re-ask rate ran from 0% to 6.9% a day over nine days. The flags read like a performance review: "why did you forget? just add a recipe so you have guidance", "we've already been over this", and, on 16 December, "are you just a different Bob every day?" One exam and nine days of re-ask checks cost about 290,000 tokens.

The first test also caught a bug we did not know about. The script that feeds Bob's daily work log missed every message that arrived while Bob was busy. On the day we checked it saw 19 of Alfred's 39 messages, including the one that started this work.

## Why it was worth doing

Memory vendors measure on lab benchmarks. We could not find anyone publishing the number on a real working relationship between one person and their agent, and we did not have one either. "It feels better" is not a result. Now every change has a before and after: the re-ask rate every night, the exam every Monday.

## What's still off

The topic docs only started on the day of the exam, so they had almost nothing about last week to offer. Low scores there were expected; next Monday's exam is the first fair test. The exam also leaves out Bob's memory files and yesterday's daily log, which he loads at the start of every session, so the real Bob does better than 4%. That becomes a fifth condition next week. The re-ask flags are an AI's judgement, and Alfred has not checked all 21 yet. And 25 questions and nine days is a small sample. We will publish the weekly numbers either way.

Article: https://workloft.ai/ships/agent-memory-exam-2026-12-20.html
