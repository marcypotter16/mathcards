
from math import gcd, lcm
from random import choice, randint
from typing import Any, SupportsIndex, cast

from sympy import Poly, invert

from mathematics.base import (
    CommUnitRing,
    DirectProduct,
    Ideal,
    PrincipalIdeal,
    factorize,
    is_prime,
)
from mathematics.poly import Polynomial
from mathematics.notation import Binding, operand, quotient_label


def localized_modulus(n: int, inverted: int) -> int:
    """Largest divisor of a positive n coprime to inverted."""
    while (factor := gcd(n, inverted)) > 1:
        n //= factor
    return n


class ZZ(CommUnitRing):
    """The ring of integers"""
    _instance: ZZ | None = None

    def __new__(cls) -> ZZ:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self) -> None:
        self.zero = 0
        self.one = 1
        self.generators = {1}

    def is_finite(self):
        return False

    def validate(self) -> None:
        pass

    def validate_element(self, element) -> bool:
        return type(element) == int

    def add(self, e1, e2):
        return e1 + e2

    def neg(self, e1):
        return -e1

    def multiply(self, e1, e2):
        return e1 * e2

    def mult_inv(self, e1: int) -> int | None:
        return e1 if e1 in (-1, 1) else None

    def pow(self, e1: Any, exp: int) -> Any:
        return pow(e1, exp)

    def is_field(self) -> bool:
        return False

    def is_domain(self) -> bool:
        return True

    @property
    def typst_str(self) -> str:
        return "ZZ"

    def gcd(self, *integers: SupportsIndex):
        return gcd(*integers)

    def lcm(self, *integers: SupportsIndex):
        return lcm(*integers)

    def get_random_element(self) -> int:
        return randint(-10, 10)

    def divides(self, e1: int, e2: int) -> int | None:
        """Return b // a if a | b in ZZ, else None. Raises ZeroDivisionError if a == 0."""
        a, b = e1, e2
        if a == 0:
            raise ZeroDivisionError("division by zero")
        q, r = divmod(b, a)
        return q if r == 0 else None

    def __repr__(self) -> str:
        return "ZZ"

    def __hash__(self) -> int:
        return hash("ZZ")

class ZZn(CommUnitRing):
    """The ring of integers modulo n"""
    typst_binding = Binding.QUOTIENT
    class ModuloGreaterThan1(ValueError):
        pass
    def __init__(self, n: int) -> None:
        if n < 2:
            raise self.ModuloGreaterThan1("The modulus has to be at least 2")
        self.n = n
        self.zero = 0
        self.one = 1
        self.elements = set(range(n))

    def is_finite(self):
        return True

    def is_field(self) -> bool:
        return is_prime(self.n)

    def is_domain(self) -> bool:
        return self.is_field()

    def add(self, e1, e2):
        return (e1 + e2) % self.n

    def neg(self, e1):
        return -e1 % self.n

    def multiply(self, e1, e2):
        return (e1 * e2) % self.n

    def pow(self, e1: Any, exp: int) -> Any:
        return pow(e1, exp, self.n)

    def mult_inv(self, e1: int) -> int | None:
        try:
            return pow(e1, -1, self.n)
        except ValueError:
            return None

    def divides(self, e1: int, e2: int) -> int | None:
        """
        Solves a * x ≡ b (mod n). Returns a valid x if a solution exists, else None.
        """
        a = e1 % self.n
        b = e2 % self.n
        
        if a == 0:
            return 0 if b == 0 else None
            
        g = gcd(a, self.n)
        
        # A solution exists if and only if g divides b
        if b % g != 0:
            return None
            
        # Reduce the equation by g
        a_prime = a // g
        b_prime = b // g
        n_prime = self.n // g
        
        # Now a_prime and n_prime are coprime, so a_prime is invertible mod n_prime
        inv = pow(a_prime, -1, n_prime)
        x = (b_prime * inv) % n_prime
        
        return x

    def reduce_mod(self, e):
        return e % self.n

    @property
    def typst_str(self) -> str:
        return f"frac(ZZ, ({self.n}))"

    def get_random_element(self) -> int:
        return randint(0, self.n - 1)

    def __str__(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return f"ZZ/({self.n})"

    def __hash__(self) -> int:
        return hash(f"ZZ{self.n}")

def is_zero_ideal(ideal: PrincipalIdeal) -> bool:
    """Test the principal generator in its base ring, including integer representatives."""
    generator = ideal.generator
    if type(generator) is int:
        from mathematics.ring_maps import integer_image
        generator = integer_image(generator, ideal.ring)
    return generator == ideal.ring.zero


class IntegerIdeal(PrincipalIdeal[int]):
    def __init__(self, generators: set[int], ring: CommUnitRing[int]) -> None:
        super().__init__(gcd(*generators), ring)
        self.generators = set(generators)

    def is_prime(self) -> bool:
        return is_prime(self.generator)

    def is_maximal(self) -> bool:
        return self.is_prime()

    def is_radical(self) -> bool:
        if self.generator == 0:
            return True
        factors = factorize(self.generator)
        return all(power == 1 for power in factors.values())

    def get_random_element(self) -> int:
        return randint(-100, 100) * self.generator

    def get_random_element_in_complementary(self) -> int:
        n = abs(self.generator)
        if n <= 1:
            raise ValueError("Complement is empty or undefined for this ideal.")

        base = randint(-50, 50) * n
        remainder = randint(1, n - 1)
        return base + remainder

    @property
    def typst_str(self) -> str:
        return "(" + ", ".join(map(str, sorted(self.generators))) + ")" if self.generators else "(0)"

    def __repr__(self) -> str:
        return self.typst_str

    def __contains__(self, item):
        generator = gcd(self.ring.n, self.generator) if isinstance(self.ring, ZZn) else self.generator
        return item % generator == 0 if generator else item == 0

class PrincipalPolyIdeal(PrincipalIdeal[Polynomial]):
    """An ideal generated by a single polynomial"""
    def __init__(self, generator: Polynomial, coeff_ring: CommUnitRing) -> None:
        self.generator = generator
        self.coefficient_ring = coeff_ring
        self.ring = PolyRing(self.coefficient_ring)

    def get_random_element(self) -> Polynomial:
        return Polynomial.create_random(self.coefficient_ring, deg=4) * self.generator

    def get_random_element_in_complementary(self) -> Polynomial:
        gen = self.generator
        if gen.is_zero:
            ... # handle zero case
        if gen.deg == 0 and self.ring.is_invertible(gen.coefficients[0]):
            raise ValueError("Complement is empty (ideal is the whole ring).")

        # 1. Pick a random multiple q * gen
        def choose_deg(max: int = 2):
            return choice(range(max+1))
        q = Polynomial.create_random(self.coefficient_ring, deg=choose_deg())
        base = q * gen

        # 2. Add a random non-zero remainder r with degree < gen.degree
        # (If gen is degree 3, remainder can be degree 0, 1, or 2)
        remainder = Polynomial.create_random(self.coefficient_ring, deg=choose_deg(gen.deg - 1))
        
        # Ensure remainder is not zero
        while remainder.is_zero:
            remainder = Polynomial.create_random(self.coefficient_ring, deg=choose_deg())

        return base + remainder

    def __contains__(self, item):
        return item // self.generator == Polynomial.zero(self.ring)

    def is_prime(self) -> bool:
        # print(f"Testing {self.generator}, {self.ring.typst_str}")
        if self.generator.is_zero:
            return True
        if isinstance(self.coefficient_ring, (ZZ, QQ)):
            p = self.generator.to_sympy(modulus=None)
            # print(p)
            return p.is_irreducible
        if isinstance(self.coefficient_ring, ZZn):
            p = self.generator.to_sympy(modulus=self.coefficient_ring.n)
            # print(p)
            return p.is_irreducible
        raise NotImplementedError

    def is_maximal(self) -> bool:
        # TODO is this true?
        return self.is_prime()

class Frac[T]: 
    def __init__(self, num: T, denom: T, ring: CommUnitRing[T] | LocalizationElement[T] = ZZ()) -> None:
        self.localization: LocalizationElement[T] | None = None
        if isinstance(ring, LocalizationElement):
            self.localization = ring
            ring = ring.ring
        self.num: T = num
        self.denom: T = denom
        if self.denom == ring.zero and self.localization is None:
            raise ZeroDivisionError
        self.ring = ring
        if self.localization is not None and not self.localization.validate_element(self):
            raise ValueError(f"Denominator {denom} is not invertible in {self.localization}")
        if hasattr(ring, "gcd") and hasattr(ring, "divides") and self.num != self.ring.zero:
            # print(f"RING: {self.ring}")
            gcd = ring.gcd(self.num, self.denom) # type: ignore
            mu1 = ring.divides(gcd, self.num) # type: ignore
            mu2 = ring.divides(gcd, self.denom) # type: ignore
            assert mu1 is not None and mu2 is not None # (they shouldn't be)
            self.num, self.denom = mu1, mu2
        if isinstance(ring, ZZ) and self.denom != ring.zero:
            if self.num == ring.zero:
                self.denom = ring.one
            elif cast(int, self.denom) < 0:
                self.num, self.denom = ring.neg(self.num), ring.neg(self.denom)

    @property
    def parent(self) -> CommUnitRing[T] | LocalizationElement[T]:
        return self.localization if self.localization is not None else self.ring

    @property
    def inv(self) -> Frac[T]:
        if self.localization is not None and self == self.localization.zero and self.localization.zero != self.localization.one:
                raise ZeroDivisionError
        return Frac(self.denom, self.num, self.parent)

    def __mul__(self, other: T | Frac[T]):
        if isinstance(other, Frac):
            if self.parent != other.parent:
                raise ValueError(f"Cannot multiply two fractions living in different rings: {self.ring} vs {other.ring}")
            return Frac(self.ring.multiply(self.num, other.num), self.ring.multiply(self.denom, other.denom), self.parent)
        else:
            return Frac(self.ring.multiply(other, self.num), self.denom, self.parent)

    def __rmul__(self, other):
        return self * other

    def __add__(self, other):
        if isinstance(other, Frac):
            if self.parent != other.parent:
                raise ValueError(f"Cannot multiply two fractions living in different rings: {self.ring} vs {other.ring}")
            num = self.ring.add(self.ring.multiply(self.num, other.denom), self.ring.multiply(self.denom, other.num))
            return Frac(num, self.ring.multiply(self.denom, other.denom), self.parent)
        else: # other has to be of type T
            num = self.ring.add(self.num, self.ring.multiply(other, self.denom))
            return Frac(num, self.denom, self.parent)


    def __radd__(self, other):
        return self + other

    def __neg__(self):
        return Frac(self.ring.neg(self.num), self.denom, self.parent)

    def __sub__(self, other):
        return self + (-other)

    def __repr__(self) -> str:
        if self.num == self.ring.zero or (self.localization is not None and self == self.localization.zero):
            return str(self.ring.zero)
        if self.denom == self.ring.one:
            return str(self.num)
        return f"(({self.num})/({self.denom}))"

    def __eq__(self, value: object) -> bool:
        if not isinstance(value, Frac) or self.parent != value.parent:
            return False
        if self.localization is not None:
            return self.localization.equal(self, value)
        return self.num == value.num and self.denom == value.denom

    def __hash__(self) -> int:
        if self.localization is not None:
            # Equivalent fractions can have different representatives.
            return hash(self.localization.typst_str)
        return hash((self.ring.typst_str, str(self.num), str(self.denom)))

    @property
    def typst_str(self) -> str:
        from mathematics.products import element_typst

        if self.localization is not None and self == self.localization.zero:
            return element_typst(self.ring.zero)
        numerator = element_typst(self.num)
        if self.denom != self.ring.one and self.num != self.ring.zero:
            return f"frac({numerator}, {element_typst(self.denom)})"
        return numerator

class LocalizationPrimeIdeal[T](CommUnitRing[Frac[T]]):
    def __init__(self, r: CommUnitRing[T], i: Ideal[T]) -> None:
        if i.ring != r:
            raise ValueError(f"Ideal {i} must be an ideal of the ring {r}")
        self.ring = r
        self.ideal = i
        self.zero = Frac(r.zero, r.one, r)
        self.one = Frac(r.one, r.one, r)

    def validate_element(self, element: Frac[T]) -> bool:
        """Ensure the fraction's denominator is in the multiplicative set (not in the ideal)."""
        frac = element
        if frac.denom in self.ideal:
            raise ValueError(f"Denominator {frac.denom} is in the ideal {self.ideal}; it is not invertible in this localization.")
        return True

    def is_invertible(self, e1: Frac[T]) -> bool:
        return not e1.num in self.ideal

    def get_random_element(self) -> Frac[T]:
        num = self.ring.get_random_element()
        den = self.ideal.get_random_element_in_complementary()
        return Frac(num, den)

    def add(self, e1: Frac[T], e2: Frac[T]) -> Frac[T]:
        return e1 + e2

    def multiply(self, e1: Frac[T], e2: Frac[T]) -> Frac[T]:
        return e1 * e2

    @property
    def typst_str(self) -> str:
        return f"{self.ring.typst_str}_({self.ideal.typst_str})"

    def __repr__(self) -> str:
        return f"{self.ring}_({self.ideal})"

class LocalizationElement[T](CommUnitRing[Frac[T]]):
    def __init__(self, r: CommUnitRing[T], el: T):
        from mathematics.products import ProductRing

        self.ring = r
        if not hasattr(r, "divides"):
            raise ValueError("Ring needs to implement the divides method")
        self.inverted_el = el
        self.factor_localizations = (
            (LocalizationElement(r.left, el[0]), LocalizationElement(r.right, el[1]))
            if isinstance(r, ProductRing) and isinstance(el, tuple) else None
        )
        self.integer_data = self._integer_data()
        self.modulus: int | None = None
        if self.integer_data is not None:
            modulus, inverted = self.integer_data
            if modulus:
                self.modulus = localized_modulus(modulus, inverted)
            elif inverted == 0:
                self.modulus = 1
        self.zero = self.element(self.ring.zero)
        self.one = self.element(self.ring.one)

    def element(self, num: T, denom: T | None = None) -> Frac[T]:
        return Frac(num, self.ring.one if denom is None else denom, self)

    def _integer_data(self) -> tuple[int, int] | None:
        base = self.ring.integer_model if type(self.ring) is RingQuot else self.ring
        if isinstance(base, (ZZ, ZZn)) and type(self.inverted_el) is int:
            return (base.n if isinstance(base, ZZn) else 0), self.inverted_el
        if isinstance(base, LocalizationElement) and base.integer_data is not None:
            modulus, inverted = base.integer_data
            return modulus, inverted * self._integer_numerator(self.inverted_el)
        return None

    @staticmethod
    def _integer_numerator(value) -> int:
        # All lower-level denominators are already units.
        while isinstance(value, Frac):
            value = value.num
        return value

    def is_finite(self) -> bool:
        if self.factor_localizations is not None:
            return all(factor.is_finite() for factor in self.factor_localizations)
        return (self.modulus is not None or self.ring.is_finite() is True
                or getattr(self.ring, "elements", None) is not None)

    def is_domain(self) -> bool:
        if self.modulus is not None:
            return self.modulus > 1 and is_prime(self.modulus)
        return self.ring.is_domain() is True and self.inverted_el != self.ring.zero

    def equal(self, left: Frac[T], right: Frac[T]) -> bool:
        """a/s = b/t iff a power of the inverted element kills at - bs."""
        if self.factor_localizations is not None:
            return all(a == b for a, b in zip(self.split(left), self.split(right)))
        r = self.ring
        difference = r.add(r.multiply(left.num, right.denom),
                           r.neg(r.multiply(right.num, left.denom)))
        if self.modulus is not None:
            return self._integer_numerator(difference) % self.modulus == 0
        if r.is_domain() is True:
            return difference == r.zero or self.inverted_el == r.zero
        if self.is_finite():
            seen = []
            while difference not in seen:
                if difference == r.zero:
                    return True
                seen.append(difference)
                difference = r.multiply(difference, self.inverted_el)
            return False
        if difference == r.zero or self.inverted_el == r.zero:
            return True
        if self._base_unit(self.inverted_el):
            return False
        raise NotImplementedError("Localization equality needs an annihilator test for this infinite ring")

    def validate_element(self, element: Frac[T]) -> bool:
        return (isinstance(element, Frac) and element.ring == self.ring
                and (element.localization is None or element.localization == self)
                and self._denominator_allowed(element.denom))

    def _denominator_allowed(self, denominator: T) -> bool:
        if self.factor_localizations is not None:
            return isinstance(denominator, tuple) and len(denominator) == 2 and all(
                factor._denominator_allowed(component)
                for factor, component in zip(self.factor_localizations, denominator)
            )
        if denominator == self.ring.one:
            return True
        if self.modulus is not None:
            return gcd(self._integer_numerator(denominator), self.modulus) == 1
        if self.integer_data is not None:
            _, inverted = self.integer_data
            denom = abs(self._integer_numerator(denominator))
            return denom != 0 and localized_modulus(denom, inverted) == 1
        if self.is_finite():
            power = self.ring.one
            seen = []
            while power not in seen:
                if self.ring.divides(denominator, power) is not None:
                    return True
                seen.append(power)
                power = self.ring.multiply(power, self.inverted_el)
            return False
        if self.inverted_el == self.ring.zero or self._base_unit(denominator):
            return True
        if isinstance(self.ring, PolyRing) and isinstance(denominator, Polynomial) and isinstance(self.inverted_el, Polynomial):
            if self.inverted_el.deg <= 0 or denominator == self.ring.zero:
                return False
            current = denominator
            for _ in range(denominator.deg // self.inverted_el.deg):
                quotient = self.ring.divides(self.inverted_el, current)
                if quotient is None:
                    return False
                if self.ring.mult_inv(quotient) is not None:
                    return True
                current = quotient
        return False

    def _base_unit(self, value: T) -> bool:
        try:
            return self.ring.mult_inv(value) is not None
        except (AttributeError, NotImplementedError):
            return False

    def is_invertible(self, e1: Frac[T]) -> bool:
        return self.validate_element(e1) and self._denominator_allowed(e1.num)

    def mult_inv(self, e1: Frac[T]) -> Frac[T] | None:
        return self.element(e1.denom, e1.num) if self.is_invertible(e1) else None

    def split(self, value: Frac[T]):
        assert self.factor_localizations is not None
        assert isinstance(value.num, tuple) and isinstance(value.denom, tuple)
        return tuple(factor.element(num, den) for factor, num, den in
                     zip(self.factor_localizations, value.num, value.denom))
    

    def get_random_element(self) -> Frac[T]:
        num = self.ring.get_random_element()
        den = self.ring.pow(self.inverted_el, randint(0, 5))
        return self.element(num, den)

    def add(self, e1: Frac[T], e2: Frac[T]) -> Frac[T]:
        return self.element(e1.num, e1.denom) + self.element(e2.num, e2.denom)

    def multiply(self, e1: Frac[T], e2: Frac[T]) -> Frac[T]:
        return self.element(e1.num, e1.denom) * self.element(e2.num, e2.denom)

    def neg(self, e1: Frac[T]) -> Frac[T]:
        return self.element(self.ring.neg(e1.num), e1.denom)

    @property
    def typst_str(self) -> str:
        from mathematics.products import element_typst

        base = operand(self.ring, Binding.QUOTIENT)
        inverted = element_typst(self.inverted_el)
        if not (isinstance(self.inverted_el, tuple) or isinstance(self.inverted_el, int) and self.inverted_el >= 0):
            inverted = f"lr(({inverted}))"
        return f"{base}[{inverted}^(-1)]"

    def __repr__(self) -> str:
        return f"({self.ring})[1/({self.inverted_el})]"


class FractionField(LocalizationPrimeIdeal):
    def __init__(self, r: CommUnitRing) -> None:
        if not r.is_domain():
            raise ValueError(f"Can't create fraction field of a non domain ({r})")
        i = PrincipalIdeal(r.zero, r)
        super().__init__(r, i)

    @property
    def typst_str(self) -> str:
        return f"\"Frac\"({self.ring})"

    def __repr__(self) -> str:
        return f"Frac({self.ring})"


class QQ(CommUnitRing):
    """The field of rational numbers"""
    _instance: QQ | None = None
    def __new__(cls) -> QQ:  # noqa: PYI034
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self) -> None:
        self.zero:      Frac[int]       = Frac(0, 1)
        self.one:       Frac[int]       = Frac(1, 1)

    def add(self, e1: Any, e2: Any) -> Any:
        return e1 + e2

    def multiply(self, e1: Any, e2: Any) -> Any:
        return e1 * e2

    def sub(self, e1: Any, e2: Any):
        return e1 - e2

    def neg(self, e1: Any) -> Any:
        return -e1

    def get_random_element(self) -> Frac[int]:
        num = randint(0, 100)
        den = randint(1, 100)
        fra = Frac(num, den)
        return fra

    def is_finite(self) -> bool:
        return False

    def is_field(self) -> bool:
        return True

    def is_domain(self) -> bool:
        return True

    def mult_inv(self, e1: Frac[int]) -> Any | None:
        return e1.inv if e1.num else None

    def __repr__(self) -> str:
        return "QQ"

    @property
    def typst_str(self) -> str:
        return "QQ"

    def __hash__(self) -> int:
        return hash("QQ")

class PolyRing[CoeffT](CommUnitRing[Polynomial[CoeffT]]):
    """
    The ring of polynomials R[x] over a given coefficient ring R.
    It is itself a UnitaryRing whose elements are Polynomial[T] instances.
    """
    def __init__(self, coefficient_ring: CommUnitRing[CoeffT]) -> None:
        self.coefficient_ring = coefficient_ring
        # Zero polynomial: 0 * x^0
        self.zero = Polynomial.zero(coefficient_ring)
        # Unit polynomial: 1 * x^0
        self.one = Polynomial({0: coefficient_ring.one}, coefficient_ring)
        self.generators = None # we'd need infinitely many

    def is_finite(self):
        return False

    def is_domain(self) -> bool:
        return self.coefficient_ring.is_domain()

    def validate(self) -> None:
        # Infinite structure, skip finite axiom checks
        pass

    def get_random_element(self) -> Polynomial[CoeffT]:
        return Polynomial.create_random(self.coefficient_ring)

    def gcd(self, *polynomials: Polynomial[CoeffT]) -> Polynomial[CoeffT]:
        return Polynomial.gcd(*polynomials)

    def divides(self, e1: Polynomial[CoeffT], e2: Polynomial[CoeffT]) -> Polynomial[CoeffT] | None:
        return e1.divides(e2)

    def mult_inv(self, e1: Polynomial[CoeffT]) -> Polynomial[CoeffT] | None:
        if e1.is_zero or e1.deg > 0:
            # print(f"The only units of a polynomial ring are the units of its ring, so {e1} is not invertible")
            return None
        inv = self.coefficient_ring.mult_inv(e1.coefficients[0])
        if inv is None:
            return None
        return Polynomial.monomial(inv, 0, self.coefficient_ring)

    def add(self, e1: Polynomial[CoeffT], e2: Polynomial[CoeffT]) -> Polynomial[CoeffT]:
        return e1 + e2

    def multiply(self, e1: Polynomial[CoeffT], e2: Polynomial[CoeffT]) -> Polynomial[CoeffT]:
        return e1 * e2

    def neg(self, e1: Polynomial[CoeffT]) -> Polynomial[CoeffT]:
        return -e1

    @property
    def typst_str(self) -> str:
        return f"{self.coefficient_ring.typst_str} [x]"

    def __repr__(self) -> str:
        return f"{self.coefficient_ring}[x]"

class RingQuot(CommUnitRing):
    typst_binding = Binding.QUOTIENT
    ring:       CommUnitRing
    ideal:      PrincipalIdeal
    integer_model: ZZ | ZZn

    def __init__(self, r: CommUnitRing, i: PrincipalIdeal, *, allow_zero=False) -> None:
        if i.ring != r:
            raise ValueError("The ideal must belong to the quotient's base ring")
        self.ring   = r
        self.ideal  = i
        generator = i.generator
        if isinstance(r, LocalizationElement) and r.integer_data is not None and isinstance(generator, Frac):
            if not r.validate_element(generator):
                raise ValueError("The ideal generator must belong to the localized ring")
            generator = r._integer_numerator(generator)
        if type(generator) is not int:
            raise ValueError("This quotient needs an integer generator")
        self.integer_model = self._integer_model(generator, allow_zero=allow_zero)
        self.zero = self.integer_model.zero
        self.one = self.integer_model.one

    def _integer_model(self, generator: int, *, allow_zero: bool) -> ZZ | ZZn:
        base = self.ring.integer_model if type(self.ring) is RingQuot else self.ring
        if isinstance(base, LocalizationElement) and base.integer_data is not None:
            modulus, inverted = base.integer_data
            n = gcd(modulus, generator)
            if n:
                n = localized_modulus(n, inverted)
            elif base.modulus == 1:
                n = 1
            elif abs(inverted) != 1:
                raise ValueError("Quotient by zero over localized integers is unsupported")
        elif isinstance(base, (ZZ, ZZn)):
            n = gcd(base.n, generator) if isinstance(base, ZZn) else abs(generator)
        else:
            raise ValueError("Integer quotient arithmetic requires an integer or cyclic base")
        if n == 1:
            if allow_zero:
                from mathematics.products import ZeroRing
                return ZeroRing()
            raise ValueError("The zero ring is not available yet")
        return ZZn(n) if n else ZZ()

    def reduce_mod(self, value):
        if isinstance(value, Frac):
            inv = self.mult_inv(self.reduce_mod(value.denom))
            if inv is None:
                raise ValueError("The denominator is not invertible in this quotient")
            value = self.multiply(self.reduce_mod(value.num), inv)
        model = self.integer_model
        return value % model.n if isinstance(model, ZZn) else value

    def validate_element(self, element) -> bool:
        return type(element) is int and element == self.reduce_mod(element)

    def get_random_element(self) -> Any:
        return self.integer_model.get_random_element()

    def add(self, e1, e2) -> Any:
        return self.reduce_mod(e1 + e2)

    def neg(self, e1) -> Any:
        return self.reduce_mod(-e1)

    def multiply(self, e1, e2) -> Any:
        return self.reduce_mod(e1 * e2)

    def mult_inv(self, e1) -> Any:
        model = self.integer_model
        if isinstance(model, ZZ):
            return e1 if e1 in (-1, 1) else None
        return model.mult_inv(e1)

    def divides(self, e1, e2) -> Any:
        return self.integer_model.divides(e1, e2)

    def is_finite(self):
        return self.integer_model.is_finite()

    def is_field(self):
        return self.integer_model.is_field()

    def is_domain(self):
        return self.integer_model.is_domain()

    @property
    def typst_str(self) -> str:
        return quotient_label(self.ring, self.ideal.typst_str)

    def __repr__(self) -> str:
        return f"({self.ring})/{self.ideal}"

class PolyRingQuot[T](PolyRing[T], RingQuot):
    """Quotient of a ring of polynomials. The ideal should be generated by monic polynomials"""
    def __init__(self, coefficient_ring: CommUnitRing[T], ideal: PrincipalPolyIdeal) -> None:
        PolyRing.__init__(self, coefficient_ring)
        self.ring = PolyRing(coefficient_ring)
        self.ideal = ideal
        min_deg = ideal.generator.deg
        self.generators = { Polynomial[T]({ power: coefficient_ring.one }, coefficient_ring) for power in range(min_deg) }

    def reduce_poly_mod(self, polynomial: Polynomial[T]) -> None:
        """Reduces the polynomial (in place)"""
        polynomial = polynomial.reduce_mod(self.ideal.generator)

    def is_field(self) -> bool:
        return self.ideal.is_maximal()

    def get_random_element(self) -> Polynomial:
        return Polynomial.create_random(self.coefficient_ring, deg=4).reduce_mod(self.ideal.generator)

    def mult_inv(self, e1: Polynomial[T]) -> Polynomial[T] | None:
        p       = e1.to_sympy()
        mod     = self.ideal.generator.to_sympy()
        try:
            dom = 'ZZ'
            match self.coefficient_ring:
                case ZZ():
                    dom = 'ZZ'
                case QQ():
                    dom = 'QQ'
                case ZZn():
                    dom = f'GF({self.coefficient_ring.n})'
                case _:
                    dom = 'ZZ'                
            p_inv = invert(p, mod, domain=dom)
            assert isinstance(p_inv, Poly)
            coefficients = {}
            for (degree,), coefficient in p_inv.as_dict().items():
                if isinstance(self.coefficient_ring, QQ):
                    numerator, denominator = coefficient.as_numer_denom()
                    coefficients[degree] = Frac(int(numerator), int(denominator))
                else:
                    coefficients[degree] = int(coefficient)
            return Polynomial(coefficients, self.coefficient_ring)
        except ValueError:
            # print(f"Warning: poly {e1} has no inverse modulo {mod}")
            return None

    @property
    def typst_str(self) -> str:
        return f"frac({self.coefficient_ring.typst_str}[x], {self.ideal.typst_str})"
    
    def __repr__(self) -> str:
        return f"({self.coefficient_ring}[x])/({self.ideal.generator})"

def find_irred_poly_in_ZZp(p: int, deg: int) -> Polynomial:
    """Implemented for p < 20, deg <= 3"""
    r = ZZn(p)
    
    # Degree 1 polynomials are always irreducible
    if deg == 1:
        return Polynomial.create_random(r, deg)

    poly = Polynomial.create_random(r, deg)
    
    def test_roots(poly, p) -> bool:
        for num in range(p):
            if poly.evaluate(num) % p == 0:
                return False
        return True

    is_irred = test_roots(poly, p)
    while not is_irred:
        poly = Polynomial.create_random(r, deg)
        # print(poly)
        is_irred = test_roots(poly, p)
        
    return poly

class FFq(PolyRingQuot):
    def __init__(self, q: int) -> None:
        f = factorize(q)
        if len(f) != 1:
            raise ValueError("Finite fields should have cardinality q = p^e")
        self.q = q
        self.p = next(iter(f.keys())) # first key
        self.e = f[self.p]
        if self.p >= 20 or self.e > 3:
            raise NotImplementedError("Finite fields implemented only up to p=19, e=3")
        self.Fp = ZZn(self.p)
        self.ideal = PrincipalIdeal(find_irred_poly_in_ZZp(self.p, self.e), self.Fp)

    def is_field(self) -> bool:
        return True

    def is_domain(self) -> bool:
        return True

    @property
    def typst_str(self) -> str:
        return f"FF_{self.q}"

    def __repr__(self) -> str:
        return f"FF_{self.q}"


if __name__ == "__main__":
    # zx = PolyRing(ZZ())
    # zxx = LocalizationElement(zx, Polynomial({2: 1}, ZZ()))
    # el = Frac[Polynomial[int]](Polynomial[int]({0: 2}, ZZ()), Polynomial[int]({8: 1}, ZZ()), zx)
    # print(el)
    # print(zxx.validate_element(el))
    z3 = ZZn(3)
    z2 = ZZn(2)
    pr = DirectProduct((z3, z2))
    print(pr)
    print(pr.elements)
