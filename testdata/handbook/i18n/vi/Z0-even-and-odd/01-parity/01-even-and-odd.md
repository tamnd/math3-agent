---
title: Chẵn và lẻ
source: content/Z0-even-and-odd/01-parity/01-even-and-odd.md
source_hash: 2fbb6f33
translator: the tests of mhb
reviewed_by: ""
---

Một số tự nhiên là **số chẵn** khi các đồng xu của nó xếp được thành cặp mà không thừa đồng nào, và là **số lẻ** khi thừa một đồng. Việc một số là chẵn hay lẻ gọi là **tính chẵn lẻ** của nó. Cách dùng đồng xu chỉ đúng với các số lớn hơn không, nên định nghĩa dùng phép nhân.

::: definition def:even (Số chẵn và số lẻ) {lean="none: Mathlib có Even và Odd, và thư viện mẫu không thêm khai báo nào cho chúng"}
Một số nguyên $n$ là chẵn khi $n = 2k$ với một số nguyên $k$. Nó là lẻ khi $n = 2k + 1$ với một số nguyên $k$.
:::

Các số nguyên là các số $\dots, -2, -1, 0, 1, 2, \dots$, và ta viết $\Z$ cho tất cả các số đó. Vậy $0$ là số chẵn vì $0 = 2 \cdot 0$, và $-3$ là số lẻ vì $-3 = 2 \cdot (-2) + 1$. Về sau bạn sẽ gặp [[square-number>|số chính phương]], cũng có tính chẵn lẻ.

::: theorem thm:even-or-odd (Chẵn hoặc lẻ) {lean="none: Mathlib có nó với tên Int.even_or_odd, và thư viện mẫu không phát biểu lại"}
(a) Mỗi số nguyên là chẵn hoặc lẻ. (b) Không số nguyên nào vừa chẵn vừa lẻ.
:::

::: proof
Chia $n$ cho $2$. Số dư là $0$ hoặc $1$, nên $n = 2k$ hoặc $n = 2k + 1$. Nếu một số nguyên vừa chẵn vừa lẻ thì $2k = 2j + 1$ và $2(k - j) = 1$. Hai lần một số nguyên là $0$, hoặc cách $0$ từ $2$ trở lên, nên không bao giờ bằng $1$.
:::

::: pitfall pit:zero-even
Số không là số chẵn. Nó bằng $2 \cdot 0$, và phép thử xếp cặp không để thừa gì vì không có gì để xếp.
:::

::: check chk:fifteen
Số $15$ là chẵn hay lẻ? Hãy viết nó theo dạng của @def:even.
:::

::: note {for=parents}
Hãy đưa cho con một nắm cúc áo và bảo con xếp thành cặp. Hãy nói về chiếc cúc còn thừa, hoặc về lý do không có chiếc nào thừa.
:::

### Chữ số tận cùng {#sec:last-digit}

Bạn không cần xếp cặp một số lượng lớn đồng xu. Chữ số tận cùng của một số cho biết [tính chẵn lẻ]{.idx} của nó.

::: proposition prop:last-digit (Chữ số tận cùng) {lean="none: thư viện mẫu không có chữ số thập phân"}
Một số tự nhiên là chẵn khi và chỉ khi chữ số tận cùng của nó là $0$, $2$, $4$, $6$ hoặc $8$.
:::

::: proof
Viết $n = 10a + d$, trong đó $d$ là chữ số tận cùng. Nếu $d = 2e$ thì $n = 2(5a + e)$ là số chẵn. Nếu $d = 2e + 1$ thì $n = 2(5a + e) + 1$ là số lẻ. Các chữ số $0$, $2$, $4$, $6$, $8$ có dạng thứ nhất, các chữ số còn lại có dạng thứ hai. Không chữ số nào có cả hai dạng, theo @thm:even-or-odd[(b)].
:::

Mệnh đề cho ta một phép thử chỉ đọc một chữ số, dù số lớn đến đâu.

::: algorithm alg:parity (Tính chẵn lẻ của một số tự nhiên)
1. gọi $d$ là chữ số tận cùng của $n$
2. nếu $d$ là $0$, $2$, $4$, $6$ hoặc $8$
3. | trả về chẵn
4. ngược lại
5. | trả về lẻ ▷ $d$ là $1$, $3$, $5$, $7$ hoặc $9$
:::
