package oddsum

import "testing"

// TestOddSum checks Theorem 2.1: the sum of the first n odd numbers is n squared.
func TestOddSum(t *testing.T) {
	for n := 0; n <= 100; n++ {
		if got := OddSum(n); got != n*n {
			t.Errorf("OddSum(%d) = %d, want %d", n, got, n*n)
		}
	}
}
