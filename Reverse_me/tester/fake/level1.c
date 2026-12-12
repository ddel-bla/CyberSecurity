/*
 * FAKE level1 re-implementation, used by the manual's "Break" step.
 *
 * Same prompt, messages and exit code as the original, and right on the
 * submitted password and on garbage. The mistake: it compares only the first
 * 13 characters (strncmp), so "__stack_check_" is accepted while the original
 * (strcmp) refuses it. rev-compare must report a difference.
 */
#include <stdio.h>
#include <string.h>

int main(void)
{
	char	input[100];

	printf("Please enter key: ");
	scanf("%99s", input);
	if (strncmp(input, "__stack_check", 13) == 0)
		printf("Good job.\n");
	else
		printf("Nope.\n");
	return (0);
}
