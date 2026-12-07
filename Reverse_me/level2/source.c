/*
 * level2 - ELF 32-bit (i386), PIE, not stripped.
 *
 * The input is a string of digits. It must start with "00"; after that every
 * group of 3 digits is converted with atoi() into one character, appended to
 * a key that already starts with 'd'. The key must end up as "delabere":
 *
 *   "00" + "101" "108" "097" "098" "101" "114" "101"
 *          'e'   'l'   'a'   'b'   'e'   'r'   'e'      -> "delabere"
 *
 *   130e        scanf("%23s", input [ebp-0x35]); return value must be 1
 *   132c/1345   input[1] == '0', input[0] == '0'      (else no())
 *   1392        memset(key [ebp-0x1d], 0, 9); key[0] = 'd'
 *   13ad..1445  while (strlen(key) < 8 && i < strlen(input)) ...
 *   1465        strcmp(key, "delabere")
 *   146d        jne -> no()                            else ok()
 *
 * no() prints "Nope." and exits with status 1.
 * The binary also contains decoy functions (xd, xxd, xxxd, xyxxd, n, ww)
 * that only print Latin filler text; nothing calls them.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void	no(void)
{
	puts("Nope.");
	exit(1);
}

void	ok(void)
{
	puts("Good job.");
}

int	main(void)
{
	char	input[24];
	char	key[9];
	char	group[4];
	size_t	i;
	int		j;

	printf("Please enter key: ");
	if (scanf("%23s", input) != 1)
		no();
	if (input[1] != '0')
		no();
	if (input[0] != '0')
		no();
	fflush(stdin);
	memset(key, 0, 9);
	key[0] = 'd';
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
	if (strcmp(key, "delabere") == 0)
		ok();
	else
		no();
	return (0);
}
