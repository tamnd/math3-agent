// Package oddsum holds the listing of Z0 Even and Odd, Section 2.2.
//
// The text prints the part of this file between a line
// "// region <name>" and the next line "// endregion".
package oddsum

// OddSum returns 1 + 3 + 5 + ... + (2n - 1), the sum of the first n odd
// numbers, by adding them one by one.
func OddSum(n int) int {
	// region sum
	s := 0
	for k := 1; k <= n; k++ {
		s += 2*k - 1 // the k-th odd number
	}
	return s
	// endregion
}
