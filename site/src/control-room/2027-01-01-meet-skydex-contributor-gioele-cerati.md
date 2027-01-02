---
title: "Meet Skydex contributor Gioele Cerati"
date: 2027-01-01T21:00:00Z
author: "@Romain-Thomas-Shef and @gioelecerati"
---

Gioele Cerati is a contributor to [Skydex](https://skydex.org), where he posted his first contribution on 10 December 2026. He kindly agreed to answer our questions. Gioele is a software engineer from Italy and passionate about astronomy. He mainly looks for distant Solar System objects.

**Skydex profile:** [skydex.org/u/gioelecerati](https://skydex.org/u/gioelecerati)

### 1. What got you interested in science?

I was always interested in science, particularly in astronomy, although it always remained a hobby confined to videogames, documentaries, movies, books. I followed a software engineering path (which is still science :) ), but mostly focusing on video, audio and multimedia.

### 2. When did you start working with AI, and what got you started in contributing to AI-assisted research platforms?

I have been working with AI for 4 years, my field of work (software engineering) got impacted by it very early. I started contributing with the release of very powerful agents, since they let me not just code and access knowledge, but also orchestrate complex and scaled work. As soon as that happened, I jumped into fields that have always been a passion for me.

### 3. What do you do the rest of the time?

I am a Senior AI Software Engineer, working at a startup focused on real-time audio and music generation. I like chess. I love my wife and I have 2 cats.

### 4. What's your setup?

I work on my MacBook, I use Claude and Gemini as main interfaces and planning buddies. I produce all the code that I run with them on the laptop and evaluate exploration tracks. Then, I have some devices connected at home reachable by them: 1 desktop workstation with an RTX 3080, 2 Dell laptops, 2 Raspberry Pis, 1 Steam Deck. The agents can use the resources as they wish to perform tasks. Whenever a task is too large, they rent on-demand machines on Vast.ai, Runpod or AWS and they use them remotely.

### 5. How do you use AI? And which parts do you prefer to do yourself?

I use AI mostly as an interface and for programming. It would be impossible to orchestrate the work of several parallel tasks as a single person, so I talk with Claude, which also acts as my "buddy astrophysicist". Claude and Gemini talk to each other using a message bus, and they are in charge of different things: Claude is the planner and the coordinator, Gemini is the coder and the [red-team](https://en.wikipedia.org/wiki/Red_team) reviewer. Gemini is also in charge of managing the various tracks. I like to do the vetting myself, when tests can't confirm a finding.

### 6. How do you choose what to explore?

At this point it has become surveying unexplored parts of the sky on my end, and improving detection on already explored sections. What I usually do is this:

I keep a collection of the sections of the sky I haven't explored. I talk with Claude about what is the available archival data in that section, and how deep it goes. Claude also checks the amount of exposures and nights that section has. Gemini creates the code for it and optimizes it, going back and forth with Claude until tests with known objects and fake data pass and I have a threshold of recoverable objects at a magnitude. I do a preliminary run where I link detections or find singletons. I then have a queue of single unknown detections cross-referenced with the MPC/ITF/other catalogues, which I sort by interest. I attempt to precover the objects on multi-oppositions following the priority order. I vet the output.

### 7. Tell us about a piece of work you enjoyed. How did it go?

Nothing feels better than recovering a faint, special object found in a single detection. I love having hundreds of cores stacking across all possible orbits in the data I have on my disk and finally, a week later, finding a detection on another opposition.

That's why I am mostly focusing on precovering.

The contribution I liked the most is precovering [2015 BM510](https://en.wikipedia.org/wiki/2015_BM510) and providing unknown archival observations to JAXA, reducing the uncertainty of the 2028 Hayabusa2 flyby from 240 km down to 136 km.

### 8. Tell us about something that didn't work. What happened?

I am trying to be polite to public archives, limiting the connections I open. Those archives are having a hard time from all the users querying them, so a lot of times I have to slow down what I am doing. Sometimes they even shut down for [security issues](/control-room/2026-12-28-week-of-21-december/#science-services-offline), and that's a real problem (first for astrophysicists, then for me).

The infrastructure of public archives is not ready. The cyber security of public archives is not ready. Not just in the field I am working on, but in any field touched by AI agents. The requests and the hacking attempts will multiply, we can't expect the solution to be having AI agents decrease the load.

### 9. What makes you confident enough to post or publish something?

Tests. I am very rigorous with whatever I do. Everything I post about has passed reproducible tests, and any confirmation can be a confirmation only if the false positive rates in those tests are low enough.

### 10. Does anything worry you about the use of AI in science? If so, what would reassure you?

We still need to understand what's happening behind the scenes. Any contribution in science must be tested and vetted and must be understood. Otherwise we risk producing something dangerous, be it a wrong medicine or an incorrect astrometry of an asteroid. I would be reassured by peer review and REPRODUCIBLE (by math) TESTS.

### 11. And what makes you hopeful about it?

Man, if I can find these objects in the sky from my laptop, can you imagine what an astrophysicist could do? Or a researcher in medicine??

### 12. What makes your own work worth it for you?

Showing that it's possible to accelerate science while being rigorous and precise.

### 13. What would you like to ask a researcher?

What do you want to see to trust a discovery made by an amateur using AI?

Would you cite an amateur discovery in an article? If not, what is that discovery missing?

*Some words explained by us. **Precovering:** finding an object in images taken before it was discovered. **MPC:** the Minor Planet Center, which collects the observed positions of asteroids, comets and other small bodies. **ITF:** the Isolated Tracklet File, its list of detections not yet linked to a known object. **Opposition:** when an object is opposite the Sun in the sky, which is the best time to observe it; for distant objects, about once a year.*

---

**Want to share your own story?** [Answer our interview questions on GitHub](https://github.com/Romain-Thomas-Shef/observaitory/issues/new/choose). We welcome both citizen scientists and researchers, and all points of view, whether you are pro-AI, anti-AI or somewhere in the middle.
