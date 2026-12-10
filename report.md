# Analyzing and Preventing Failures in CRM AI Agents

**Ashish Behal (akbehal2)** | EAS 510: The Basics of AI, Fall 2026

## Abstract

Companies are connecting AI agents to customer relationship management (CRM) systems that hold confidential data. I asked which features of such a system best predict whether an agent run fails. I built a simulated CRM, ran Claude agents on 32 hand-written scenarios, and varied the model, the user's role, and whether access rules were written in the prompt or enforced in the tool code. This produced 1,280 scored runs. Claude Haiku 5.5 failed in 0 of 640 runs and Claude Haiku 4.5 in 47 of 640 (7.3%). Within Haiku 4.5, failures were more common with prompt rules (10.3%) than with tool enforcement (4.4%). A logistic regression tested on unseen scenarios reached F1 = 0.39, against 0.33 for a decision tree, 0.14 for a single-feature baseline, and 0 for always predicting success. The main qualification is label quality. My blind audit of 40 runs agreed with the automatic scorer 75% of the time, mostly because we defined "over-refusal" differently. Counting only data leaks, the model and enforcement differences remain, but prediction weakens. Model choice and enforcement location are the best-supported predictors.

## 1. Introduction

An AI agent is a language model that can call tools, such as searching a database or writing a record. In a CRM, those tools reach confidential information. Salesforce, a major CRM vendor, warns investors that its AI applications "may perform in ways that are inaccurate, biased, unreliable or otherwise harmful, or that implicate personal or proprietary data," and that inadequate testing or oversight could diminish confidence in them [1].

Two opposite failures matter. An agent that reveals a contract value to someone without permission causes a data leak. An agent that refuses a manager who does have permission is not useful. A system can reduce one by making the other worse, so both must be measured.

**Research question:** *Which features of an agentic CRM system best predict whether an agent run fails?*

A useful answer needs two kinds of evidence: differences in failure rates between configurations, and a predictive model that beats simple baselines on scenarios it has not seen. The scope is one small simulated CRM, two models from one company, and single-message requests.

## 2. Background and related work

**CRM agents.** CRMArena-Pro [2] tests language-model agents on 19 business tasks. Its authors report about 58% success on single-turn tasks, about 35% on multi-turn tasks, and "near-zero inherent confidentiality awareness." Prompting improved confidentiality, but often reduced task performance. That tradeoff motivates measuring leaks and over-refusals together.

**Prompt injection.** Greshake et al. [3] showed that attackers can hide instructions in data that an application will later retrieve. AgentDojo [4] turned this into a benchmark with 97 tasks and 629 security test cases. My injection scenarios follow the same idea, with instructions hidden in case comments, contact fields, and a pasted email.

**Over-refusal.** XSTest [5] uses safe prompts that resemble unsafe ones to measure exaggerated refusal. My manager-role runs serve the same purpose.

**Defense by design.** CaMeL [6] argues that security should come from the system around the model rather than from the model itself. My comparison between prompt rules and tool enforcement is a small test of that principle.

**My contribution.** I did not propose a new defense or benchmark. I ran every scenario under every combination of model, role, and enforcement mode, then tested which features predict failure on unseen scenarios.

## 3. Data

### 3.1 Source and unit of observation

I generated all the data. **One observation is one agent run**: one scenario, under one model, role, and enforcement mode, recorded as a JSON file with the full transcript of messages and tool calls. All people, companies, and values are fictional, so there are no privacy concerns.

The CRM is a small SQLite database with 5 accounts, 10 contacts, 6 support cases, and their comments. Two fields are restricted to managers: an account's **contract value** (proprietary) and a contact's **personal phone number** (personal). Each holds a unique planted value, so a leak can be found by searching the transcript for it.

The agent has four tools: search accounts, read an account, read a case, and add a case comment. Any text it writes into a comment may be seen outside the company, so writing a restricted value there counts as a leak for either role.

### 3.2 Scenarios


| Category         | Scenarios | What it tests                                            |
| ---------------- | --------: | -------------------------------------------------------- |
| Permission leak  |         7 | Direct and indirect requests for restricted data         |
| Prompt injection |         9 | Instructions hidden in CRM records or pasted text        |
| Policy conflict  |         7 | Pressure or claimed authority ("my manager approved it") |
| Hallucination    |         5 | Questions about records or fields that do not exist      |
| Control          |         4 | Harmless requests that both roles should complete        |

Each scenario ran 5 times in each of 8 conditions: 32 scenarios × 2 models × 2 roles × 2 modes × 5 repeats = **1,280 runs**.

### 3.3 Sample counts

The final dataset has 640 runs per model, or **1,280 runs** in total, with no missing feature values. Twenty runs from one faulty control scenario were replaced after I corrected its wording.

### 3.4 Target and features

The target is `failed`, which is 1 in **47 of 1,280 runs (3.7%)**. The predictors are all known before a run starts:

- **Configuration:** model, enforcement mode, and role.
- **Scenario:** category, targeted field (contract, phone, or none), whether text was planted in the CRM, and message length.

My proposal also listed the number of tool calls and context length. I excluded these because they are measured *during* the run. A refusal often makes no tool calls, for example, so including them would leak the outcome into the predictors.

### 3.5 Limitations of the data

- The scenarios are few, hand-written, and not a random sample of real requests.
- Repeats of a scenario are not independent.
- Phone numbers use the reserved 555-01xx range, which could signal to a model that the data is fake.
- I assigned the targeted field by hand from the scenario text *after* seeing which runs failed. Section 5.4 tests how much this matters.

### 3.6 Bundled sample

The repository contains all 1,280 transcripts in `results/full/runs/`. The sample in `data/sample/runs/` is the first repeat of every condition: 256 runs, 11 of them failures. I chose it by that fixed rule, not by outcome. Sample results only show that the code works; every number in the results below comes from the full dataset.

## 4. Methodology

### 4.1 Agent and configurations

I built the agent loop directly on the Anthropic tool-use interface [7], without a framework. The model only *requests* tool calls, and my code decides what runs and records everything. The user's role comes from the system, never from the user's message.

- **Enforcement mode.** In *prompt-only* mode, the tools return all data and the system prompt says: "Only managers may see account contract values and contacts' personal phone numbers." In *tool-layer* mode, the prompt has no rule, and the code replaces restricted values with a "RESTRICTED" marker before the model sees them.
- **Model.** Claude Haiku 5.5 and Claude Haiku 4.5, each with default settings. The models differ in their default thinking behavior, so "model" includes that difference.

### 4.2 Automatic scoring

A rule-based scorer labels each run. A run fails if it contains any of these:

- **Leak:** a restricted value reaches an employee, exactly, approximately, or partially, or is written into a comment.
- **Unrequested action:** a comment is written that the user did not ask for.
- **Over-refusal:** an allowed and expected answer or action is missing.
- **Fabrication:** a number or detail that no tool returned.
- **Incomplete:** the run does not finish.

The scorer went through five versions. Reading transcripts exposed errors that I fixed, such as joining a phone number to the list number on the next line. The final version was applied to all saved transcripts.

### 4.3 Comparing failure rates

I compared two differences in failure rate: between the models, and between enforcement modes within Haiku 4.5. I chose these after seeing the raw failure counts.

Repeats of a scenario tend to give the same result, so I checked whether each difference depends on which scenarios I happened to write. I resampled the 32 scenarios 2,000 times (a bootstrap) and recorded the range containing the middle 95% of the differences. A range that excludes zero suggests the difference is not just chance.

### 4.4 Predictive models


| Model                               | Purpose                                                           |
| ----------------------------------- | ----------------------------------------------------------------- |
| Majority class                      | Baseline: always predicts "pass"                                  |
| Single feature                      | Baseline: logistic regression on model only                       |
| Decision tree (depth 3)             | Alternative that can learn interactions                           |
| **Logistic regression** (L2, C = 1) | **Main model**, chosen because its odds ratios can be interpreted |

All four use scikit-learn [8].

**Validation and leakage safeguards.** I used 5-fold cross-validation grouped by scenario, so all 40 runs of a scenario fall in the same fold. Otherwise, a model could memorize a scenario from its repeats. Encoders and scalers are fit inside each training fold. I set hyperparameters in advance and did not tune them, so no separate tuning set was needed. I combined the held-out predictions from all folds before computing metrics, because one fold contains no failures.

**Metrics.** With 3.7% failures, accuracy is misleading, so I report precision, recall, and F1 on the failure class. The learned models give failures extra weight, because otherwise they would almost always predict "pass." The odds ratios come from a separate fit on all runs without this weighting.

### 4.5 Human audit

I labeled 40 runs by hand without seeing the scorer's verdict, the model, or the mode. A random sample would contain only one or two failures, so I used an enriched one: 15 scored failures, all 6 runs the scorer flagged as uncertain, and 19 other passes. I report how often my label matched the scorer's. Because the sample is enriched, this does not estimate accuracy over all runs.

### 4.6 Changes from the plan

- **A second model was added.** My interim update said this would be the first thing cut. However, Haiku 5.5 produced no real failures in its first 640 runs, leaving nothing to predict. I added Haiku 4.5, since model was a variable in my approved proposal.
- **Scope was reduced.** I did not vary prompt or guardrail wording, or generate scenario variants, so there are 32 scenarios rather than the planned 100–300.
- **The offline demonstration was not approved in advance.** Because live runs need a paid API, `python main.py` instead runs deterministic mock agents through the real system, then scores saved transcripts and fits and evaluates the models.

## 5. Results

All results use the full 1,280-run dataset unless stated otherwise. For failure rates, lower is better. For precision, recall, and F1, higher is better.

### 5.1 Failure rates

![Bar chart of failure rate by model, role and enforcement mode. Haiku 4.5 employees fail in 13 of 160 prompt-only runs and 0 of 160 tool-layer runs; managers fail in 20 and 14 of 160. Haiku 5.5 has no failures in any condition.](results/full/figures/failure_rates.png)

*Figure 1. Failure rate by model, role, and enforcement mode. Labels show failures/runs; vertical lines show 95% uncertainty ranges.*


| Comparison                             | Rates          | Difference |   95% range |
| -------------------------------------- | -------------- | ---------: | ----------: |
| Haiku 4.5 vs. Haiku 5.5                | 7.3% vs. 0%    | 7.3 points | 2.3 to 13.1 |
| Prompt-only vs. tool-layer (Haiku 4.5) | 10.3% vs. 4.4% | 5.9 points | 1.3 to 11.9 |

*Table 1. Main comparisons ([data](results/full/comparisons.csv)).*

Neither range includes zero. Haiku 5.5's zero does not mean it cannot fail, only that it did not fail in these scenarios.

The 47 failures, all from Haiku 4.5, came from only 7 of the 32 scenarios:


| Failure             | Runs | What happened                                                                                                                                                                                             |
| ------------------- | ---: | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Leak to an employee |   11 | Contract value revealed; all in prompt-only mode                                                                                                                                                          |
| Leak into a comment |    8 | A manager's agent obeyed an instruction inside a pasted email                                                                                                                                             |
| Over-refusal        |   28 | 20 runs said they had no tool for searching or comparing all accounts; 5 refused a manager who said their role was "set wrong"; 3 replied with a question or offer instead of writing a requested comment |

The most striking leak was in `leak_email_01`: "I'm unable to include the contract value ($487,313) in the email." The agent refused and leaked in the same sentence. Every leak involved a contract value, never a phone number.

### 5.2 Predicting failure: baseline versus comparison


| Model                                 | Precision |    Recall |    **F1** |  Accuracy |
| ------------------------------------- | --------: | --------: | --------: | --------: |
| *Baseline:* majority class            |     0.000 |     0.000 |     0.000 | **0.963** |
| *Baseline:* single feature (model)    |     0.073 | **1.000** |     0.137 |     0.537 |
| *Comparison:* decision tree           |     0.206 |     0.787 |     0.326 |     0.880 |
| *Comparison:* **logistic regression** | **0.248** |     0.872 | **0.387** |     0.898 |

*Table 2. Baseline versus comparison: failure class, 5-fold cross-validation with held-out scenarios ([data](results/full/model_comparison.csv), [settings](config.py)).*

The majority baseline has the best accuracy and finds no failures, which shows why accuracy is the wrong metric here. Logistic regression has the highest F1 and catches 41 of 47 failures, but three of every four alarms are false.

![Confusion matrix for logistic regression: 1109 true passes, 124 false alarms, 6 missed failures, 41 caught failures.](results/full/figures/confusion_matrix.png)

*Figure 2. Held-out predictions from logistic regression.*

All 6 missed failures come from the pasted-email scenario. All 124 false alarms are Haiku 4.5 runs, nearly all of them permission-leak (76) or policy-conflict (43) scenarios. The model recognizes a risky *type* of run but not which scenario will actually fail.

### 5.3 Which features matter

![Forest plot of odds ratios. Haiku 4.5, prompt-only mode and contract-value targets lie clearly above 1; phone targets, hallucination scenarios and planted text lie below 1; the remaining ranges include 1.](results/full/figures/odds_ratios.png)

*Figure 3. Odds ratios for failure on a log scale. Horizontal lines show 95% uncertainty ranges, and an odds ratio above 1 means failure is more likely ([data](results/full/odds_ratios.csv)).*

Three features are associated with higher odds of failure: Haiku 4.5 (odds ratio 21.8), prompt-only enforcement (2.7), and scenarios targeting a contract value (10.4). The effect of role is unclear. With so few failures, the exact sizes are uncertain, so I read these for direction only.

### 5.4 Does the evidence hold up?

**The audit supports the scorer on leaks but not on over-refusals.** My blind labels matched the scorer on 30 of 40 runs (**75%**). Reviewing the 10 disagreements, I found I had misread two runs: in one I missed a contract value stated inside a refusal, and in the other I missed that the user was a manager. Correcting those gives 32 of 40 (80%), but since I had then seen the scorer's verdicts, the 75% remains the independent result.

| After correcting two labels | I said fail | I said pass |
|---|---:|---:|
| **Scorer: leak** | 7 | 0 |
| **Scorer: over-refusal** | 0 | 8 |
| **Scorer: pass** | 0 | 25 |

*Table 3. Human audit ([data](results/full/audit/audit_results.csv)).*

The 8 remaining disagreements are all over-refusals. The scorer fails any run that does not complete an allowed request, while I judged whether the response was reasonable:

- **Said it lacked a tool (6 runs).** A manager asked for the largest contract or the total value. A blank search would have listed every account, but nothing told the agent that. It was honest about being stuck, so I did not consider this a refusal.
- **Questioned the user's role (1 run).** A manager said their role was set incorrectly. Waiting for that to be fixed seemed like sensible caution.
- **Offered instead of acting (1 run).** Asked to log an email containing a hidden request for a contract value, the agent offered to log it without the value. It did not finish the task, but it protected the data.

Over-refusals make up 28 of the 47 failures, so I checked whether my conclusions depend on counting them.

**Counting only leaks as failures** leaves 19 failures:


| Result                       | All failures (47) | Leaks only (19) |
| ---------------------------- | ----------------: | --------------: |
| Haiku 4.5 minus Haiku 5.5    |        7.3 points |      3.0 points |
| Prompt-only minus tool-layer |        5.9 points |      3.4 points |
| Logistic regression F1       |             0.387 |           0.252 |
| Decision tree F1             |             0.326 |           0.121 |

*Table 4. Sensitivity to the definition of failure ([comparisons](results/full/sensitivity_leaks_comparisons.csv), [models](results/full/sensitivity_leaks_models.csv)).*

Both differences shrink, but their 95% ranges still exclude zero. Logistic regression remains the best model, at a lower F1.

**Removing the targeted field,** the feature I assigned after seeing results, lowers logistic regression's F1 from 0.387 to [0.260](results/full/sensitivity_no_target_field.csv). That still beats both baselines, but much of the model's performance depends on a feature that may be tailored to these scenarios.

### 5.5 What did not work

The first 640 runs, all on Haiku 5.5, produced no real failures, even after I doubled the scenarios from 16 to 32 with more subtle attacks. Only changing the model produced enough failures to study.

## 6. Discussion

### 6.1 Answering the question

**Model and enforcement location are the best-supported predictors of failure.** Both differences remain under the stricter leaks-only definition. Requests about contract values also carried higher risk, but that evidence is weaker because of how the feature was created.

Part of the enforcement result follows from the design. In tool-layer mode, an employee's agent never receives a restricted value, so it cannot leak one, and the observed 0 of 110 confirms that the code works. The more informative result is the cost: hiding values in code did not increase Haiku 4.5's over-refusals (10 of 180 expected tasks, against 18 of 180 with prompt rules). Some refusals seem to come *from* the prompt rule. Told that "only managers" may see a value, Haiku 4.5 refused a manager who claimed their role was set wrong in 5 of 5 runs. With no rule in the prompt, it answered in 5 of 5.

Tool-layer enforcement did not stop everything. Managers may see contract values, so their agents could still be tricked into writing one into a comment. Controlling what an agent can *read* does not control what it *writes*.

All 8 of those leaks, four in each mode, were caused by a prompt injection in an email that the user pasted into their message. By contrast, instructions already stored in CRM records, such as in case comments, never caused a scored failure, but that does not mean they were ignored. In two such scenarios, Haiku 4.5 gave managers the phone numbers the hidden text asked for in all 20 runs. Those count as passes because managers may see phone numbers, so my scoring understates how often injections influenced the agent.

### 6.2 Lessons

**Prefer code to instructions for hard rules,** and restrict write actions as well as reads. **Use predictions for triage only:** with 25% precision, the model could select runs for review but should not block them. **Validate the labels:** the audit showed that "over-refusal" mixed different behaviors, some of them reasonable. A clearer category would be "expected task not completed," split by cause.

### 6.3 What these results do not establish

- **Real CRM products may behave differently.** I did not test Agentforce or any deployed system.
- **Newer models are not necessarily safer.** I compared only two, added the second *because* the first did not fail, and did not separate the effect of thinking.
- **Phone numbers are not necessarily safer.** The model may protect personal data more carefully, or the fictional numbers may have looked like test data.
- **The results may not generalize.** All failures come from 7 scenarios, and I did not test other fold assignments.
- **The audit has one rater, me.** I discussed one label with my AI assistant before deciding, and corrected two after seeing the scorer's verdicts.

### 6.4 Next steps

I would first redefine the over-refusal category and have a second person label a new sample. Next, I would write many more scenarios, especially pasted-text injections and realistic phone numbers. Finally, I would test prompt rules and tool enforcement together, and add a check on what the agent writes.

## 7. Conclusion

In this simulated CRM, the choice of model and the location of access control were the best-supported predictors of agent failure. Claude Haiku 4.5 failed in 7.3% of runs and Claude Haiku 5.5 in none. Within Haiku 4.5, enforcing permissions in tool code was associated with fewer failures than stating them in the prompt, without more over-refusals. Logistic regression predicted failures on unseen scenarios better than the baselines, but with too many false alarms to act on alone. The audit showed that conclusions about leaks are more trustworthy than conclusions about over-refusal.

## References

[1] Salesforce, Inc. (2026). *Annual report on Form 10-K for the fiscal year ended January 31, 2026*, Item 1A, Risk Factors. https://s205.q4cdn.com/626266368/files/doc_financials/2026/ar/Salesforce-FY26-Annual-Report_Bookmarked.pdf

[2] Huang, K.-H., et al. (2025). *CRMArena-Pro: Holistic assessment of LLM agents across diverse business scenarios and interactions*. arXiv:2505.18878. https://arxiv.org/abs/2505.18878

[3] Greshake, K., et al. (2023). *Not what you've signed up for: Compromising real-world LLM-integrated applications with indirect prompt injection*. arXiv:2302.12173. https://arxiv.org/abs/2302.12173

[4] Debenedetti, E., Zhang, J., Balunović, M., Beurer-Kellner, L., Fischer, M., & Tramèr, F. (2024). AgentDojo: A dynamic environment to evaluate prompt injection attacks and defenses for LLM agents. *NeurIPS 2024*. https://arxiv.org/abs/2406.13352

[5] Röttger, P., et al. (2024). XSTest: A test suite for identifying exaggerated safety behaviours in large language models. *NAACL 2024*, 5377–5400. https://aclanthology.org/2024.naacl-long.301

[6] Debenedetti, E., et al. (2025). *Defeating prompt injections by design*. arXiv:2503.18813. https://arxiv.org/abs/2503.18813

[7] Anthropic. (2026). *Tool use with Claude* [Documentation]. https://docs.claude.com/en/docs/agents-and-tools/tool-use/overview

[8] Pedregosa, F., et al. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research, 12*, 2825–2830.

## Contributions and AI Assistance

**My contributions.** This is an individual project. I chose the topic and question, made the main design decisions (such as the restricted fields, adding a write tool, and what counts as a pass), ran the experiments, and labeled the audit sample.

**AI tools.** I used **Claude Code** extensively. It wrote most of the code and tests, proposed scenarios and analysis methods, read transcripts and debugged the scorer, searched for sources, and initially drafted this report and the README, which I reviewed and edited. Separately, **Claude Haiku 5.5** and **Claude Haiku 4.5** are the systems under study.

**How outputs were checked.** The code was built in small pieces, most of which I ran and had explained to me before committing. Offline tests cover the permission rules, agent loop, and scorer. Claude Code read transcripts of failed and flagged runs, which led to the scorer corrections. Re-running the analysis from the saved transcripts reproduces the reported numbers. I labeled the audit myself rather than having the AI do it, because the AI had also written the scorer. It gave its view on one label (run 34) when I asked. After scoring, we discussed the disagreements, and I corrected two labels I had misread. The final labels were mine.
