/*
 * FAKE level2 re-implementation, used in notes/reverse_me.md to show that rev-compare catches it.
 *
 * Same prompt, messages and exit codes as the original, and right on the
 * submitted password and on garbage. The mistake: it does not implement the
 * algorithm (digits -> characters -> "delabere"), it only compares the input
 * with the known password. Other valid keys such as 00357108097098101114101
 * are refused, while the original accepts them. rev-compare must report it.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void)
{
	char	input[24];

	printf("Please enter key: ");
	if (scanf("%23s", input) == 1
		&& strcmp(input, "00101108097098101114101") == 0)
	{
		puts("Good job.");
		return (0);
	}
	puts("Nope.");
	exit(1);
}
