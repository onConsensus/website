---
title: "Implementing Fault-Tolerant Services Using the State Machine Approach: A Tutorial"
slug: state-machine-approach
paper_authors: ["Fred B. Schneider"]
venue: "ACM Computing Surveys 22(4), pp. 299–319"
year: 1990
doi: "10.1145/98163.98167"
paper_url: "https://www.cs.cornell.edu/courses/cs614/2003sp/papers/Sch90.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Three replicas can all count one successful reservation and still disagree on who holds the seat. Schneider explains what they must execute in common."
key_results:
  - "Deterministic replicas that start in the same state and process the same requests in the same order produce the same states and outputs."
  - "Coordinating replicas requires both agreement on the requests delivered and an order for processing them."
  - "The failure model determines what evidence a client can accept when replicas return results."
tags: [state-machine-replication, consensus, fault-tolerance]
---

{% include research-revision.html %}

## Who got the last seat?

A ferry has one seat left and three reservation servers. Anya and Ben each send a request to reserve it. Every server receives both requests. The reservation rule grants the first request and declines the second. The server at the quay processes Anya first. The one at the ticket office processes Ben first. Both report zero seats remaining, yet each has promised a different passenger the trip.

Schneider calls attention to two duties that this service must satisfy. The replicas need to receive the requests they are supposed to process. They also need to agree on the relative order in which they process them. Sending the two reservations to every server satisfies the first duty in the example. The two contradictory tickets show why the second matters.[^replicas]

## Replay one agreed sequence

Give each replica the same starting record and the sequence “reserve for Ben, reserve for Anya.” On the first step, each replica writes Ben's name and confirms the booking. On the second, each reads the occupied seat and declines. This argument can be repeated after any number of commands. If the replicas agree before a step, a deterministic command and identical input make them agree after it.[^machine]

Suppose a discount expires at noon. If each machine checks its own clock while charging Ben, one can grant the discount and another can refuse it. Agreeing on the two passengers' order has left a price-setting input unspecified. If policy calls for a timestamp assigned when the request is accepted, that value can travel in the agreed request. Whether the timestamp accurately represents the moment of acceptance is a separate promise the service must support.

## What evidence reaches the passenger?

In a model where a server may stop but always follows the rules until it stops, a reply from a functioning replica has a different meaning than in a model where a faulty server may invent replies. Schneider examines both models. A rule for ordering reservations and a rule for trusting a ticket answer different parts of the service design.[^replicas]

Read sections 3.1 and 3.2 with the competing bookings in mind. Then follow one way to establish the order through [Raft’s replicated log](/papers/in-search-of-an-understandable-consensus-algorithm/).

[^machine]: Fred B. Schneider, [1990 journal paper](https://www.cs.cornell.edu/courses/cs614/2003sp/papers/Sch90.pdf), discussion of state machine semantics. The ferry is an illustrative example.
[^replicas]: Schneider, [published record and paper](https://doi.org/10.1145/98163.98167), section 3, especially the coordination requirements and comparison of Byzantine and fail-stop failures.
