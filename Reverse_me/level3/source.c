/*
 * level3 - ELF 64-bit (x86-64), PIE, not stripped.
 *
 * Same algorithm as level2 with other constants: the input must start with
 * "42", the key starts with '*' (42) and every 3-digit group becomes one
 * character. The key must end up as "********":
 *
 *   "42" + "042" x 7  ->  '*' + '*' x 7  ->  "********"
 *
 *   134a        scanf("%23s", input [rbp-0x40]); return value must be 1
 *   1365/137b   input[1] == '2', input[0] == '4'   (else ___syscall_malloc())
 *   13ab        memset(key [rbp-0x21], 0, 9); key[0] = '*'
 *   13c7..145c  while (strlen(key) < 8 && i < strlen(input)) ...
 *   1475        ret = strcmp(key, "********")
 *   1483..1572  switch (ret): only case 0 calls ____syscall_malloc()
 *
 * The function names are there to mislead: ___syscall_malloc() prints
 * "Nope." and exits with status 1, ____syscall_malloc() prints "Good job.".
 * The switch on the strcmp() result (cases -2..5 and 115) is obfuscation:
 * every case other than 0 fails. The decoy functions wt, nice, try, but,
 * this, it, not, that and easy only print a word; nothing calls them.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void	___syscall_malloc(void)
{
	puts("Nope.");
	exit(1);
}

void	____syscall_malloc(void)
{
	puts("Good job.");
}

int	main(void)
{
	char	input[31];
	char	key[9];
	char	group[4];
	size_t	i;
	int		j;
	int		ret;

	printf("Please enter key: ");
	if (scanf("%23s", input) != 1)
		___syscall_malloc();
	if (input[1] != '2')
		___syscall_malloc();
	if (input[0] != '4')
		___syscall_malloc();
	fflush(stdin);
	memset(key, 0, 9);
	key[0] = '*';
	group[3] = '\0';
	i = 2;
	j = 1;
	while (strlen(key) < 8 && i < strlen(input))
	{
		group[0] = input[i];
		group[1] = input[i + 1];
		group[2] = input[i + 2];
		key[j] = (char)atoi(group);
		i += 3;
		j++;
	}
	key[j] = '\0';
	ret = strcmp(key, "********");
	switch (ret)
	{
		case -2:
		case -1:
		case 1:
		case 2:
		case 3:
		case 4:
		case 5:
		case 115:
			___syscall_malloc();
			break ;
		case 0:
			____syscall_malloc();
			break ;
		default:
			___syscall_malloc();
			break ;
	}
	return (0);
}
