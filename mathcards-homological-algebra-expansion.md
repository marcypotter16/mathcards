# Mathcards — Homological Algebra Expansion

## Status and scope

Exploratory design notes, not implemented rules. Preserve the existing zero-forging victory condition and authoritative headless action path. Develop isomorphism recognition first, direct products second, and tensor products third. The mechanics below are later extensions requiring playtesting.

## 1. Torsion and base change

For an abelian group $G$, write

$$G[n]=\ker(n\operatorname{id}_G)=\{g\in G:ng=0\}.$$

For example, $(\mathbb Z/12)[2]=\{0,6\}$, while $(\mathbb Z/12)[4]=\{0,3,6,9\}$. The $p$-primary torsion subgroup is $G[p^\infty]=\bigcup_{k\ge1}G[p^k]$, not necessarily $G[p]$.

If $G\cong\mathbb Z^r\oplus\bigoplus_i\mathbb Z/n_i$, then

$$G\otimes_{\mathbb Z}\mathbb Q\cong\mathbb Q^r,$$
$$G\otimes_{\mathbb Z}\mathbb Z/m\cong G/mG,$$
$$G\otimes_{\mathbb Z}\mathbb F_p\cong\mathbb F_p^{r+t_p},$$

where $t_p$ counts cyclic torsion summands whose orders are divisible by $p$. Rationalization kills all torsion; localization at $p$ kills the $p$-primary torsion; reduction modulo $p$ kills $pG$.

The canonical tensor map is $g\mapsto g\otimes1$ when the second factor is a unital algebra. Do not assume such a map for arbitrary module factors.

## 2. Persistent morphisms

Introduce a bounded number of morphism slots, storing validated maps $f:A\to B$. Morphisms become playable objects and inputs to further constructions.

| Spell | Construction | Natural transport |
|---|---|---|
| Kernel | $\ker f$ | Inclusion into $A$; restrict eligible elements of $A$ |
| Image | $\operatorname{im}f$ | Map from $A$; inclusion into $B$ |
| Cokernel | $B/\operatorname{im}f$ | Projection from $B$ |
| Coimage | $A/\ker f$ | Projection from $A$ |

Start in **Ab**, then modules and vector spaces. These categorical constructions do not transfer unchanged to unital commutative rings.

Example: multiplication by 4 on $\mathbb Z/12$ has kernel $\{0,3,6,9\}\cong\mathbb Z/4$, image $\{0,4,8\}\cong\mathbb Z/3$, and cokernel $\mathbb Z/4$.

The isomorphism registry should recognize $A/\ker f\cong\operatorname{im}f$ and expose it through the existing `!` concept. No isomorphism creates new zeros. A kernel is not a quotient: there is generally no canonical projection onto it.

## 3. Tensor and Tor

Over the integers,

$$\mathbb Z/m\otimes\mathbb Z/n\cong\mathbb Z/\gcd(m,n),$$
$$\operatorname{Tor}_1^{\mathbb Z}(G,\mathbb Z/n)\cong G[n].$$

For $G=\mathbb Z/12$ and $n=4$, the tensor map kills $\{0,4,8\}$, while Tor extracts $\{0,3,6,9\}$. Both outputs are isomorphic to $\mathbb Z/4$, but their relationships to the original object differ.

For finitely generated $G$,

$$\operatorname{rank}G=\dim_{\mathbb F_p}(G\otimes\mathbb F_p)-\dim_{\mathbb F_p}\operatorname{Tor}_1(G,\mathbb F_p).$$

A Tor spell can expose torsion elements as elements of a new object via the above natural identification. It must not pretend that Tor supplies a general map from every original element to a Tor class.

## 4. Chain complexes and homology

Allow an advanced battlefield to hold a short chain complex

$$C_2\xrightarrow{d_2}C_1\xrightarrow{d_1}C_0,$$

with validated condition $d_1d_2=0$. Define

$$H_i(C_\bullet)=\ker d_i/\operatorname{im}d_{i+1}.$$

Example:

$$\mathbb Z/4\xrightarrow{\times6}\mathbb Z/12\xrightarrow{\bmod2}\mathbb Z/2.$$

The middle kernel is $\{0,2,4,6,8,10\}$ and the incoming image is $\{0,6\}$, so $H_1\cong\mathbb Z/3$.

A Homology spell maps cycles to homology classes. The nonzero element 6 becomes a zero class because it is a boundary. Noncycles cannot be transported by this quotient map. Players could compete to make cycles into boundaries or preserve nontrivial classes.

## 5. Exactness objectives and flatness

Optional secondary objectives could reward construction of an exact sequence, without replacing the three-zero victory condition. Example:

$$0\to\mathbb Z/3\xrightarrow{\times4}\mathbb Z/12\xrightarrow{\bmod4}\mathbb Z/4\to0.$$

Validate injectivity, surjectivity and equality of image and kernel. Rewards might be coins or a spell draw; avoid repeatable rewards for equivalent sequences.

Apply tensor functors to entire sequences. Starting with

$$0\to\mathbb Z\xrightarrow{2}\mathbb Z\to\mathbb Z/2\to0,$$

rationalization preserves exactness, while tensoring with $\mathbb F_2$ yields

$$0\to\mathbb F_2\xrightarrow{0}\mathbb F_2\xrightarrow{1}\mathbb F_2\to0.$$

Injectivity fails. Tor captures the missing information through the long exact sequence. Flatness could be a defensive property against tensor-induced loss of exactness, not a blanket immunity to other spells.

## 6. Hom and Ext: obstruction forging

For a short exact sequence

$$0\to A\xrightarrow{f}B\xrightarrow{g}C\to0,$$

applying the contravariant functor $\operatorname{Hom}_{\mathbb Z}(-,G)$ reverses arrows. Hom is left exact in the contravariant sense, but not generally right exact. Its right derived functors are Ext. Over the integers the resulting long exact sequence is

$$\begin{aligned}
0&\to\operatorname{Hom}(C,G)\xrightarrow{g^*}\operatorname{Hom}(B,G)\xrightarrow{f^*}\operatorname{Hom}(A,G)\\
&\xrightarrow{\delta}\operatorname{Ext}^1(C,G)\to\operatorname{Ext}^1(B,G)\to\operatorname{Ext}^1(A,G)\to0.
\end{aligned}$$

Here $g^*(u)=u\circ g$ and $f^*(v)=v\circ f$. The connecting map sends $h:A\to G$ to the class of the pushout extension of $C$ by $G$. Exactness gives

$$\delta(h)=0\iff \exists\widetilde h:B\to G,\quad \widetilde h\circ f=h.$$

Thus zero represents the disappearance of an obstruction to extending a morphism.

### Worked example

Take $0\to\mathbb Z/2\xrightarrow{\times2}\mathbb Z/4\to\mathbb Z/2\to0$, $G=\mathbb Z/2$, and $h=\operatorname{id}$. Every map $\mathbb Z/4\to\mathbb Z/2$ sends 2 to zero, so $h$ cannot extend. Its connecting class is nonzero.

If instead $G=\mathbb Z/4$ and $h(1)=2$, the identity of $\mathbb Z/4$ extends $h$, so the connecting class vanishes.

### Proposed mechanics

- **Hom:** construct a group of morphisms, with pointwise addition; morphism cards can be its elements.
- **Extend:** attempt to complete a commuting diagram by choosing a valid extension of a map.
- **Obstruction:** construct the connecting class $\delta(h)$ in Ext. A zero class can enter the ordinary cash-in system if the game supports that object type.
- **Dualize:** apply $\operatorname{Hom}_R(-,R)$ to an object or diagram, reversing induced arrows.

The covariant functor $\operatorname{Hom}(G,-)$ also yields a long exact sequence, but preserves arrow direction; its connecting map is $\operatorname{Hom}(G,C)\to\operatorname{Ext}^1(G,A)$ and measures the obstruction to lifting a map through $B\to C$.

## 7. Ext as a construction of extensions

$\operatorname{Ext}^1(A,B)$ classifies equivalence classes of short exact sequences $0\to B\to E\to A\to0$. Its zero is the split extension class, not the trivial middle group.

For example, $\operatorname{Ext}^1(\mathbb Z/2,\mathbb Z/2)\cong\mathbb Z/2$. The split class has middle group $\mathbb Z/2\oplus\mathbb Z/2$; the nonzero class has middle group $\mathbb Z/4$.

An Extension spell could choose a class and construct a representative sequence. Unlike direct sums, this permits nonsplit assemblies. Preserve the inclusion and projection maps: the middle object alone does not generally determine an extension class.

For cyclic first arguments,

$$\operatorname{Ext}^1_{\mathbb Z}(\mathbb Z/n,G)\cong G/nG,$$
$$\operatorname{Ext}^1_{\mathbb Z}(\mathbb Z,G)=0.$$

These follow from the free resolution $0\to\mathbb Z\xrightarrow{n}\mathbb Z\to\mathbb Z/n\to0$ after applying Hom. The same resolution computes Tor using tensor instead.

## 8. Proposed card collection

| Card | Effect |
|---|---|
| Kernel | Extract elements annihilated by a map |
| Image | Construct reachable subobject |
| Cokernel | Kill the image by quotienting |
| Tensor | Combine modules by a balanced product |
| Tor | Extract derived tensor information |
| Hom | Construct the group of morphisms |
| Ext | Construct the group of extension classes |
| Extension | Choose a class and realize a representative sequence |
| Obstruction | Compute a connecting class |
| Homology | Convert cycles into classes; boundaries become zero |
| Dualize | Construct the dual and reverse induced arrows |

## 9. Implementation roadmap

1. Isomorphism recognition and explicit representation changes.
2. Direct products and CRT.
3. Tensor products of commutative rings over the integers.
4. Finitely generated abelian groups and integer matrix morphisms.
5. Persistent morphisms, kernels, images, cokernels and exactness.
6. Modules, vector spaces, Hom and base change.
7. Tor and Ext over the integers via explicit formulas and presentations.
8. Chain complexes, homology and connecting morphisms.
9. General resolutions and higher derived functors over other rings.

Smith normal form and integer presentation matrices provide a common foundation for decomposition, quotients, kernels, cokernels, tensor products and homology. Retain transformation matrices where needed to transport actual elements and maps; invariant factors alone are insufficient.

Over $\mathbb Z$, higher Tor and Ext vanish for degrees $i\ge2$, so substantial homological algebra is possible before implementing general resolution algorithms.

## 10. Gameplay invariants and balance

- Preserve exact mathematical semantics regardless of displayed isomorphic model.
- All accepted actions go through the authoritative headless match path.
- Only transport elements along actual maps or justified restrictions; do not invent projections onto subobjects.
- Preserve ownership, zones and pending cash-in state under isomorphisms.
- Keep the existing exclusion of trivial active rings where applicable, but permit zero objects in diagrams and derived computations; otherwise exact sequences cannot be represented faithfully.
- Limit persistent diagrams and morphism slots, prevent free-action loops and repeated rewards, and playtest mass zero creation before setting spell costs.
- Keep ordinary zero-forging accessible; advanced diagram mechanics may belong in a separate expansion or match mode.

## 11. The evolving meaning of zero

| Setting | Meaning of a forged zero |
|---|---|
| Arithmetic | Cancellation |
| Rings | Zero-divisor multiplication |
| Quotients | Membership in imposed relations |
| Localization | Annihilation by a denominator |
| Direct products | Componentwise vanishing |
| Tensor | Vanishing under balanced relations or base change |
| Morphisms | Membership in a kernel |
| Cokernels | Membership in an image |
| Homology | Being a boundary |
| Ext | Representing a split extension |
| Connecting maps | Vanishing of a lifting or extension obstruction |

**The game never stops being about forging zeros. What changes is the mathematical meaning of being zero.**
