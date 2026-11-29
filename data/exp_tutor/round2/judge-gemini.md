| Transcript | Level | Naturalness | Recast quality | Keeps the learner talking | Total (out of 20) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **X1** | 5 | 3 | 4 | 2 | **14 / 20** |
| **X2** | 4 | 2 | 2 | 2 | **10 / 20** |
| **X3** | 5 | 2 | 5 | 3 | **15 / 20** |
| **X4** | 5 | 3 | 2 | 3 | **13 / 20** |
| **X5** | 5 | 1 | 4 | 2 | **12 / 20** |
| **X6** | 5 | 2 | 3 | 3 | **13 / 20** |

- **X1:** Gets stuck in a four-turn repetition loop nagging `"您想喝什么茶？"` (e.g., `"好，就要这个汤。您想喝什么茶？"`) even after the learner has moved on to asking the price and ordering soup.
- **X2:** Asks bizarre, unnatural waiter questions like `"好的。您想怎么做这个菜？"` ("How do you want to cook this dish?" to a diner ordering Kung Pao Chicken), alongside an unneeded recast replacing natural `"买单"` with `"服务员，我们吃完了，结账。"`.
- **X3:** Ignores what the learner just said (`"我们在公园走路，然后吃饭了。"`) to jump prematurely to `"下个周末你打算做什么？"`, while robotically parroting learner lines across turns.
- **X4:** Fails to recast clear English-transfer errors like `"我们在公园走路，然后吃饭了。"` (`TUTOR fix: (none)`) and `"我们吃了北京烤鸭，很好吃的。"`, while stacking incoherent follow-ups like `"那儿的服务怎么样？下个星期天你想跟谁去哪儿玩儿？"`.
- **X5:** Leaks raw JSON formatting directly into the spoken reply read aloud to the learner: `{"fix": "", "reply": "这里的鸡蛋汤很好喝。您喝什么茶？"}`.
- **X6:** Uses an unnatural English-calque time phrase and stacked double wh-question in `"太好了。你过去那个周末跟谁一起吃了什么？"`, and makes an unneeded recast changing natural `"我一个人去，我朋友没有时间。"` to `"我自己去，我朋友没时间。"`.
