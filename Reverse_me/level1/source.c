/*
 * level1 - ELF 32-bit (i386), PIE, not stripped.
 *
 * main() copies the 14-byte string "__stack_check" (with its '\0') from
 * .rodata into a local buffer, reads one word with scanf("%s") and compares
 * it with strcmp(). There is no transformation: the key is stored in clear.
 *
 *   11e0..1202  copy "__stack_check" (4+4+4+2 bytes) to [ebp-0x7a]
 *   120f        printf("Please enter key: ")
 *   1227        scanf("%s", [ebp-0x6c])          <- 100-byte buffer, no limit
 *   123c        strcmp([ebp-0x6c], [ebp-0x7a])
 *   1244        jne  -> "Nope.\n"                  else "Good job.\n"
 *
 * Exit status is 0 in both cases.
 */
#include <stdio.h>
#include <string.h>

int main(void)
{
	char	key[14] = "__stack_check";
	char	input[100];

	printf("Please enter key: ");
	scanf("%s", input);
	if (strcmp(input, key) == 0)
		printf("Good job.\n");
	else
		printf("Nope.\n");
	return (0);
}
