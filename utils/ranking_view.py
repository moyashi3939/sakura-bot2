"""Views for opening the remainder of a public ranking privately."""

import discord


class PrivateRankingPages(discord.ui.View):
    def __init__(self, entries: list[str], owner_id: int, title: str, page_size: int = 10):
        super().__init__(timeout=180)
        self.entries = entries
        self.owner_id = owner_id
        self.title = title
        self.page_size = page_size
        self.page = 0
        self._refresh_buttons()

    def _refresh_buttons(self):
        last_page = max(0, (len(self.entries) - 1) // self.page_size)
        self.previous_button.disabled = self.page == 0
        self.next_button.disabled = self.page >= last_page
        self.page_counter.label = f"{self.page + 1}/{last_page + 1}"

    def make_embed(self) -> discord.Embed:
        start = self.page * self.page_size
        description = "\n\n".join(self.entries[start : start + self.page_size])
        embed = discord.Embed(title=self.title, description=description, color=discord.Color.gold())
        embed.set_footer(text=f"{self.page + 1}/{max(1, (len(self.entries) + self.page_size - 1) // self.page_size)}ページ")
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "このランキングはボタンを押した人だけ操作できます。", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="前へ", style=discord.ButtonStyle.secondary)
    async def previous_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page -= 1
        self._refresh_buttons()
        await interaction.response.edit_message(embed=self.make_embed(), view=self)

    @discord.ui.button(label="1/1", style=discord.ButtonStyle.secondary, disabled=True)
    async def page_counter(self, interaction: discord.Interaction, button: discord.ui.Button):
        pass

    @discord.ui.button(label="次へ", style=discord.ButtonStyle.secondary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page += 1
        self._refresh_buttons()
        await interaction.response.edit_message(embed=self.make_embed(), view=self)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


class ShowLowerRanking(discord.ui.View):
    """A public button that reveals ranks 11+ only to the clicking user."""

    def __init__(self, entries: list[str], title: str):
        super().__init__(timeout=180)
        self.entries = entries
        self.title = title

    @discord.ui.button(label="11位以下を表示", style=discord.ButtonStyle.primary, emoji="🔒")
    async def show_lower(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.entries:
            await interaction.response.send_message("11位以下のデータはありません。", ephemeral=True)
            return
        pages = PrivateRankingPages(self.entries, interaction.user.id, self.title)
        await interaction.response.send_message(
            embed=pages.make_embed(),
            view=pages,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

