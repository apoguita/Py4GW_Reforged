# Native game packet catalogue

Status: generated
Scope: Game packet IDs in one Windows client executable
Authority: Static registration tables in `Gw.exe` and the [Py4GW label reference](packet-opcodes.md)

Executable SHA-256: `8e50edfb83515fabfec50bfd9d17968e8635a39b4c3e796e311bbc5cd15e5878`

Use the direction and header together. The executable contains 674 distinct pairs. The name columns show what Py4GW and its legacy listener call the same number. Those names can vary by build. The executable check establishes the ID and direction only. It does not establish a gameplay effect or prove the packet is used.

| Direction | Native IDs | Py4GW label | Legacy label only | Unnamed |
|---|---:|---:|---:|---:|
| [Client to server](#client-to-server) | 191 | 104 | 33 | 54 |
| [Server to client](#server-to-client) | 483 | 246 | 69 | 168 |
| Total | 674 | 350 | 102 | 222 |

## Client behavior labels

Ghidra analysis supports **209 descriptive labels** among the 222 records without a dictionary name. The other 13 have a separate comparison with public tables below. These labels describe the observed client code. They are not original protocol symbols. The two dictionary columns below remain unchanged.

| Direction | Header | Descriptive label | Evidence from the client |
|---|---|---|---|
| CtoS | `0x0004` (4) | `TRADE_STATE_REQUEST` | The trade state machine reaches this header-only builder after a state check and records a pending state. The exact action is unresolved. |
| CtoS | `0x000A` (10) | `CLIENT_SYSTEM_INFORMATION` | The game connection callback collects system information and copies the total physical memory value into this record. It submits the record on the same game channel as the regular client requests, before a separate follow-up report. |
| CtoS | `0x0013` (19) | `QUEST_LOG_STATE_RESET` | The quest log path resets a local field to the unset value and posts a notification before invoking the header-only builder. |
| CtoS | `0x0017` (23) | `AGENT_COMMANDER_OTHER_AGENT` | The agent commander checks the selected character and sends its agent ID only on the branch for a character other than the local player. |
| CtoS | `0x0020` (32) | `OBSERVER_AUTO_CAMERA_SETTING` | The observer view checks the automatic camera preference at startup. The two UI branches send one or zero and update that same preference. |
| CtoS | `0x0021` (33) | `EFFECT_SOURCE_AGENT_AND_BUFF` | The effect control initializes and checks the source agent ID and buff ID. Its conditional click handler passes those same two fields to this builder in that order. |
| CtoS | `0x0031` (49) | `SOURCE_ITEM_TO_OTHER_AGENT` | The item helper checks the source item and target agent IDs. It uses this builder for a validated nonlocal target and a separate single-item builder for the local player. |
| CtoS | `0x0036` (54) | `GUILD_REGISTRATION_REQUEST` | The guild registration screen checks the registration service and forwards a selection and two text fields to the builder. |
| CtoS | `0x003C` (60) | `SKILL_PLACEMENT_CHOICE` | The skill placement dialog passes the selected slot on confirmation. The alternate path passes a sentinel through the same submission routine. |
| CtoS | `0x0042` (66) | `VIEW_AGENT_ID_REQUEST` | The view handler passes the agent ID through this branch when the paired player login number route is unavailable and the agent passes validation. |
| CtoS | `0x0043` (67) | `OBSERVER_MAP_WINDOW_REQUEST` | The map window callback resolves a nonzero value and submits the value only if the client observer check succeeds. |
| CtoS | `0x0044` (68) | `VIEW_PLAYER_LOGIN_NUMBER_REQUEST` | The view handler sends the validated player login number. When omitted by the caller it first looks up that number on the character agent. |
| CtoS | `0x0055` (85) | `CHARACTER_APPEARANCE_SUBMIT` | The customization dialog reads the character summary, packs the selected appearance fields into a single value and submits it on confirmation. |
| CtoS | `0x005A` (90) | `SKILL_CAPTURE_DISMISS` | The skill capture interface sends this header without a skill on dismissal. Confirming a selected skill invokes a different builder. |
| CtoS | `0x0065` (101) | `BOOK_ITEM_REFERENCE` | The book interface passes an item ID through an item-table check to this single-ID builder. |
| CtoS | `0x0066` (102) | `SOURCE_AND_TARGET_ITEM_IDS` | The caller validates two distinct item roles and passes both IDs to the record builder. |
| CtoS | `0x0067` (103) | `ITEM_INVENTORY_PAGE` | The caller checks the source item and page, then passes the selected page and inventory context to the builder. |
| CtoS | `0x006A` (106) | `ITEM_DYE_MIX` | The caller validates the destination item and dye count. The builder copies the dye list into the record. |
| CtoS | `0x0070` (112) | `INVENTORY_OR_TRADE_ITEM_REFERENCE` | Inventory bag and trade cart paths call the same item validator and pass one item ID to this builder. |
| CtoS | `0x007F` (127) | `UPGRADE_ITEM_REFERENCE` | The caller requires an existing upgrade item and passes its ID to the builder. |
| CtoS | `0x0080` (128) | `TARGET_INVENTORY_AND_ITEM` | The caller validates the target inventory and item. The builder carries both identifiers. |
| CtoS | `0x0081` (129) | `ITEM_UPGRADE_DIALOG_CLOSE` | The item upgrade window sends this header from its pre-destroy handler. The first button invokes the frame close routine that dispatches that event. |
| CtoS | `0x0082` (130) | `ITEM_UPGRADE_DIALOG_ALTERNATE_BUTTON` | The second button on the same item upgrade dialog sends a distinct header before calling the frame teardown routine. The server outcome is unconfirmed. |
| CtoS | `0x0085` (133) | `EQUIPMENT_SPECIFICATION_REQUEST` | The template save path resolves an inventory and clears its equipment specification readiness flag before submitting the inventory ID. Incoming 348 sets the flag. |
| CtoS | `0x0086` (134) | `PVP_ITEM_EQUIPMENT_SELECTION` | The caller validates a PvP item index, unlocks and equipment slot. The builder copies the selected unlocks. |
| CtoS | `0x008C` (140) | `MAP_LOAD_CONTEXT_FALLBACK` | After the map context event, the client checks its result and performs file archive lookups on the zero result path before sending this header. |
| CtoS | `0x008D` (141) | `BOARD_CYCLE_LOOKUP` | The board interface passes a cycle selection to a two-key lookup. A recent cache hit bypasses this builder. |
| CtoS | `0x008E` (142) | `OBSERVED_GAME_KEY` | The caller looks up a game key in the observation table and forwards that key to the builder. |
| CtoS | `0x0092` (146) | `MISSION_MASK_SUBMISSION` | The mission manager passes its mask size and buffer to a builder that checks the mission mask length. |
| CtoS | `0x0093` (147) | `QUEUED_MISSION_ID` | The mission manager compares incoming mission entries, queues IDs and passes the next queued ID to this builder. |
| CtoS | `0x0094` (148) | `LANGUAGE_SELECTION_FIRST_USE` | The language selector routes its first usage branch to this builder when the preference changes and a client flag permits it. |
| CtoS | `0x0095` (149) | `LANGUAGE_SELECTION_SECOND_USE` | The same selector routes its second usage branch to a different builder with the selected language. |
| CtoS | `0x0096` (150) | `TOURNAMENT_INSTANCE_REQUEST` | The caller checks the tournament and instance IDs. The request routine consults a timestamp and can suppress a repeat. |
| CtoS | `0x0098` (152) | `PARTY_BUTTON_REQUEST_WHEN_FLAG_CLEAR` | The party button selects this request when the tested party flag is clear. The party client checks eligibility and marks the request pending. The server action is unresolved. |
| CtoS | `0x0099` (153) | `PARTY_BUTTON_REQUEST_WHEN_FLAG_SET` | The paired party button branch requires the same flag to be set. The battle guide also invokes this request from a dialog control. The server action is unresolved. |
| CtoS | `0x00B5` (181) | `GUILD_TRANSACTION_TEXT_AND_MODE` | Three guild transaction branches supply a bounded string and transaction ID to one builder. Each branch selects a different mode. |
| CtoS | `0x00B6` (182) | `GUILD_INVITATION_ACCEPT` | The invitation list stores the returned transaction ID in its acceptance field. Both invitation variants use this builder with the selected invitation data. |
| CtoS | `0x00B7` (183) | `GUILD_INVITATION_ALTERNATE_RESPONSE` | The other invitation list action submits the same invitation fields through a distinct builder without setting the acceptance field. The specific outcome is unresolved. |
| CtoS | `0x00B9` (185) | `GUILD_ALLIANCE_SELECTED_GUILD_ID` | The alliance dialog passes the selected guild ID through the transaction dispatcher. The builder pairs that ID with the transaction ID. |
| CtoS | `0x00BB` (187) | `GUILD_MEMBER_TRANSACTION_WITHOUT_TARGET` | Two member dialog actions route through the guild dispatcher without a target operand. The builder includes only the transaction ID. The precise actions remain unresolved. |
| CtoS | `0x00BC` (188) | `GUILD_ALLIANCE_TRANSACTION_ONLY` | This alliance dialog branch supplies no target operand. The builder includes only the transaction ID after the header. |
| CtoS | `0x00BE` (190) | `GUILD_ANNOUNCEMENT_SUBMIT` | The guild editor loads the current announcement into its text control. Confirming reads the edited text and submits it after a guild rank check. |
| CtoS | `0x00BF` (191) | `GUILD_ALLIANCE_TEXT_AND_MODE` | The alliance dialog routes text derived from the selection to a bounded wide string copy. Two dispatcher branches share this builder and supply different mode values. |
| CtoS | `0x00C0` (192) | `CHARACTER_VOTE` | The caller checks the vote range. The builder pairs a text field with the vote value. |
| StoC | `0x0007` (7) | `TRADE_SINGLE_OFFER_RESET` | The client clears the offer record used for incoming item updates, clears one session flag and notifies listeners. |
| StoC | `0x0009` (9) | `TRADE_SESSION_RESET` | The client clears the trade session fields and releases both offer collections. The reason for the reset is unresolved. |
| StoC | `0x000A` (10) | `PENDING_TRANSACTION_RESULT` | The handler matches a pending transaction by ID, updates its state and stores the second field as the result code. |
| StoC | `0x000B` (11) | `GAME_COMMAND_RESULT_LATCH` | The game command code resets a shared result when starting a transaction. The handler stores the incoming value only while that result is zero. |
| StoC | `0x0010` (16) | `ACCOUNT_PRIMARY_UNLOCK_BIT_CLEAR` | The client clears one bit in the first account unlock set, trims empty trailing words and notifies listeners with the index. |
| StoC | `0x0011` (17) | `ACCOUNT_UNLOCK_ENTRY_REMOVAL` | The account unlock routine removes the matching entry and decreases the list count. |
| StoC | `0x0012` (18) | `ACCOUNT_SECONDARY_UNLOCK_BIT_CLEAR` | The same clear routine operates on a separate account unlock set and sends a distinct notification. |
| StoC | `0x0013` (19) | `ACCOUNT_TIMER_REMOVE` | The client removes a matching timed record from the account list and recalculates timing for the first remaining entry. |
| StoC | `0x0014` (20) | `ACCOUNT_TIMER_UPDATE` | The client uses an ID and two relative intervals to compute deadlines from the client clock and initializes the reminder mask. |
| StoC | `0x0015` (21) | `ACCOUNT_TIMER_THRESHOLD_CHECK` | The handler finds an account timer by ID, checks the remaining interval and tracks which notification thresholds have been reached. |
| StoC | `0x0017` (23) | `ACCOUNT_PRIMARY_UNLOCK_BIT_SET` | The handler sets an indexed bit in the same account unlock set cleared by the primary removal path and conditionally posts additional details. |
| StoC | `0x0019` (25) | `ACCOUNT_UNLOCK_LIST_UPDATE` | The handler copies a counted list and the account unlock routine updates the entry and posts a notification. |
| StoC | `0x001C` (28) | `ACCOUNT_SECONDARY_UNLOCK_BIT_SET` | The handler sets a bit in the second account unlock set and conditionally reports the index. |
| StoC | `0x0023` (35) | `AGENT_POSITION_SYNC_CHECK` | The handler checks an agent and compares local state with the incoming value. A mismatch can trigger a position diagnostic. |
| StoC | `0x0024` (36) | `AGENT_SYNC_AND_ASYNC_FIELD_UPDATE` | The client checks both agent records, applies the same value to each through a shared setter and invokes the agent notification routine. The field meaning remains unknown. |
| StoC | `0x0026` (38) | `AGENT_MOVEMENT_FLAGS_UPDATE` | The handler resolves the agent and passes the incoming flags to a routine that checks movement state and merges selected bits. |
| StoC | `0x0032` (50) | `ACCOUNT_NAME_DATA_UPDATE` | The handler forwards six values to a routine that updates account name data and issues a notification. |
| StoC | `0x0035` (53) | `AVATAR_CHARACTER_MODIFIERS` | The avatar routine looks up the character and stores two floating point modifiers after checking that neither is zero. |
| StoC | `0x0036` (54) | `ATTRIBUTE_MODIFIER_SEQUENCE_REMOVAL` | The attribute routine checks the pending modifier sequence, removes the matching entry and records the sequence. |
| StoC | `0x0038` (56) | `AVAILABLE_ATTRIBUTE_POINTS_UPDATE` | The routine applies pending modifiers to the incoming point balance and prevents a negative available total. |
| StoC | `0x0039` (57) | `PARTY_ATTRIBUTE_STATE_UPDATE` | The attribute routine looks up a party attribute record by agent ID, writes its final word and reports the ID and value. The precise field meaning is unresolved. |
| StoC | `0x003C` (60) | `PLAYER_FLAG_MASK_UPDATE` | The handler uses the player index to clear and set bits in a player flags field and reports the resulting mask. |
| StoC | `0x004A` (74) | `QUEST_MARK_AND_REMOVE` | The client sets a quest bit consulted by map location tags, removes the matching log entry and clears the active quest if it matches. |
| StoC | `0x004D` (77) | `QUEST_MARKER_AND_DESTINATION_UPDATE` | The client looks up the quest, sets a log state flag, copies the marker data and updates the destination map before reporting the change. |
| StoC | `0x004E` (78) | `QUEST_TRACKER_OPTIONAL_ENTRY` | The client sends a single record to a notification registered by the quest task tracker. An all zero input sends an empty list instead. |
| StoC | `0x005B` (91) | `CHARACTER_CLIENT_FLAGS_UPDATE` | The handler replaces the client flags word. Character routines explicitly check its synthetic character flag when resolving agents. |
| StoC | `0x0066` (102) | `HERO_COMMAND_MOVE_TO_POINT` | The CommandMoveToPoint diagnostic names the action. The routine resolves an active hero and stores the incoming destination. |
| StoC | `0x0067` (103) | `ALL_FLAG_POSITION_UPDATE` | The client copies three coordinates into the shared flag position and stores an additional value alongside them. |
| StoC | `0x0068` (104) | `SKILL_HOTKEY_SELECTION` | The skill routine matches a slot by two inputs, checks the hotkey index and notifies the client about the selection. |
| StoC | `0x0069` (105) | `SKILLBAR_SLOT_INDEX_CLEAR` | For a matching skillbar the client replaces the stored slot index with an out-of-range value and reports the previous skill and event. |
| StoC | `0x0071` (113) | `HENCHMAN_AGENT_ID_INSERT` | The handler searches the sorted henchman agent ID list and inserts the incoming ID at its ordered position. |
| StoC | `0x0072` (114) | `HERO_ACTIVATE` | HeroActivate checks for an existing activation and records the hero, agent, inventory and AI mode. |
| StoC | `0x0075` (117) | `HERO_DEACTIVATE` | HeroDeactivate resolves the agent and removes the active hero entry. |
| StoC | `0x0076` (118) | `HERO_DISABLE` | HeroDisable looks up the hero in the pool and sets the disabled flag. |
| StoC | `0x0077` (119) | `HERO_ENABLE` | HeroEnable looks up the hero and clears the flag set by the disable routine. |
| StoC | `0x0078` (120) | `HERO_UNLOCK_LIST_NOTIFICATION` | The handler transforms a counted list into records for an event handled by the hero unlock interface. |
| StoC | `0x0079` (121) | `HERO_POOL_VALUE_UPDATE` | The handler finds an existing hero in the pool and writes the supplied value to a separate field from the enable and disable flag before notifying listeners. |
| StoC | `0x007A` (122) | `SERVER_HINT` | The handler passes a hint ID and content to a UI routine that rejects client-only hint IDs. |
| StoC | `0x007B` (123) | `HINT_QUEUE_DISMISS_BY_ID` | The same queue that receives server hints looks up the child by the supplied ID and removes it or starts its dismissal. |
| StoC | `0x007C` (124) | `WORLD_CHARACTER_SUMMARY_INPUT` | The handler stores a world value that the character summary builder reads and passes into summary construction. Its specific meaning is unresolved. |
| StoC | `0x0087` (135) | `PLAYER_COMPOSITE_REBUILD` | The client releases existing handles in an indexed slot, creates a player composite and applies a counted series of component updates. |
| StoC | `0x0088` (136) | `PLAYER_COMPOSITE_RELEASE` | The handler checks the same slot array used by the composite builder and releases and clears both handles if present. |
| StoC | `0x008B` (139) | `MAP_INITIALIZATION_BUFFER_SETUP` | The client stores two map dimensions, sizes the accumulation buffer and resets the write position. A zero length invokes map initialization immediately. |
| StoC | `0x008C` (140) | `MAP_BIT_REGION_UPDATE` | The handler bounds the region against map dimensions and marks spans in the map bit array before notifying map and compass listeners. |
| StoC | `0x008D` (141) | `MISSION_MAP_ICON_WRITE` | The client populates an indexed mission map icon with coordinates, option, model and additional data before notifying listeners. |
| StoC | `0x008E` (142) | `MISSION_MAP_ICON_CLEAR` | The handler validates the icon index, releases associated storage, clears the record and announces the index. |
| StoC | `0x008F` (143) | `MISSION_MAP_ICON_OPTION_UPDATE` | The client checks the indexed map icon, writes its option field and notifies listeners. |
| StoC | `0x0092` (146) | `COMPASS_COORDINATE_NOTIFICATION` | The handler expands a signed coordinate pair and forwards it with two more values to an event registered by the compass. |
| StoC | `0x0095` (149) | `MISSION_COMPLETION_AND_BONUS_UPDATE` | One flag selects normal or hard mode. Two other flags independently set or clear mission completion and bonus completion in the corresponding bitsets. |
| StoC | `0x0096` (150) | `MAP_LOCATION_TAG_FLAGS` | The handler decodes two pairs of flags and optional detail fields for a notification registered by the map location tag control. |
| StoC | `0x0097` (151) | `MISSION_COMPLETE_NOTIFICATION` | The client dispatches the mission completion event with buffered data, then releases the buffer and resets its counters. |
| StoC | `0x009C` (156) | `MORALE_ENTRY_UPDATE` | The morale routine finds or creates an entry, writes the supplied value and posts a notification. |
| StoC | `0x00A7` (167) | `CHARACTER_OR_GADGET_VIEW_EVENT` | The client selects the character or gadget view by agent type. Both paths record the same two incoming values in a view event. |
| StoC | `0x00A8` (168) | `POSITIONAL_SOUND_ENTRY` | The handler assembles a position. Its helper resolves a sound resource and stores the resulting audio handle with that position. |
| StoC | `0x00AB` (171) | `MISSION_OBJECTIVES_RESET` | The client releases the mission objective array, clears its count and resets associated state before posting a notification. |
| StoC | `0x00B2` (178) | `PET_ADD` | PetAdd checks for an existing pet and creates the record for the incoming agent. |
| StoC | `0x00B3` (179) | `PET_REMOVE` | PetRemove resolves the pet by agent and decreases the active entry count. |
| StoC | `0x00B4` (180) | `PET_RENAME` | PetRename resolves the pet by agent and copies the new name into its record. |
| StoC | `0x00BE` (190) | `PLAYER_AGENT_RERENDER_NOTIFICATION` | The client issues the model rerender event when the supplied agent ID matches the local player agent lookup. |
| StoC | `0x00BF` (191) | `SCORE_DATA_APPEND` | The handler appends a counted block to the buffer consumed by the score finalization and time slice routines. |
| StoC | `0x00C0` (192) | `SCORE_SUMMARY_WINDOW` | The game view passes the event data to the score summary controller when it creates the window. |
| StoC | `0x00C1` (193) | `SCORE_DATA_FINALIZATION` | The handler passes two fields and buffered data into the score routine, then releases and clears the staging state. |
| StoC | `0x00C7` (199) | `VENDOR_WINDOW_INLINE_LIST` | The handler copies a counted inline list and passes it with two values to the same vendor window notification that can consume the merchant item buffer. |
| StoC | `0x00C8` (200) | `VENDOR_WINDOW_THREE_VALUES` | The client supplies three packet values to the shared vendor window event and leaves the optional field empty. |
| StoC | `0x00C9` (201) | `VENDOR_WINDOW_TWO_VALUES` | The compact variant supplies two packet values and shared window state without a list. |
| StoC | `0x00CA` (202) | `VENDOR_WINDOW_BUFFERED_ITEMS` | The handler includes the accumulated merchant item list and count in the vendor window event and resets the count afterwards. |
| StoC | `0x00CE` (206) | `ITEM_UNLOCK_DIALOG_NOTIFICATION` | The client sends a fixed discriminator and two supplied values to a notification registered by the item unlock dialog. |
| StoC | `0x00CF` (207) | `SKILLBAR_ADRENALINE_GAIN` | The client adds the supplied amount to eligible skill slots and caps the result at each skill's adrenaline requirement. |
| StoC | `0x00D0` (208) | `SKILLBAR_ADRENALINE_RESET` | The handler clears both adrenaline fields across all eight slots of the matching skillbar. |
| StoC | `0x00D1` (209) | `SKILL_COUNTER_PAIR_SET` | The skill routine matches an entry and sets both counters to the supplied value. |
| StoC | `0x00D2` (210) | `SKILL_COUNTER_PAIR_REDUCTION` | The skill routine clears both counters on a match and reduces the other active counters with a zero floor. |
| StoC | `0x00D3` (211) | `LEARNABLE_SKILLS_BITSET_LOAD` | The client resizes the learnable skill bitset and copies a supplied block of skill flags into it. |
| StoC | `0x00D4` (212) | `MERCHANT_ITEM_LISTS_FLUSH` | The client sends both merchant item lists and their counts to a single notification, then clears both counts. |
| StoC | `0x00D5` (213) | `SKILL_CAPTURE_WINDOW_DISMISS` | The notification reaches the skill capture window and invokes the same frame dismissal routine used by its local controls. |
| StoC | `0x00D6` (214) | `SKILL_COPY_REPLACEMENT` | The routine checks distinct source and target skills, validates the copy index and updates the skill inventory. |
| StoC | `0x00D7` (215) | `MERCHANT_ITEM_LIST_APPEND` | The handler appends the incoming batch of item IDs to the merchant list used by the buffered vendor window event. |
| StoC | `0x00DE` (222) | `LEARNABLE_SKILL_BIT_CLEAR` | The routine clears the indexed bit in the learnable skill set and checks for an associated count record. |
| StoC | `0x00E7` (231) | `SKILL_SLOT_ADRENALINE_AND_RECHARGE_RESET` | The client matches a skill ID and event within one skillbar, clears both adrenaline fields and writes a sentinel to the recharge field. |
| StoC | `0x00FC` (252) | `FOE_COUNTERS_UPDATE` | The client updates the foes killed and foes to kill fields and passes the pair to a notification. |
| StoC | `0x0106` (262) | `RECENT_CHAT_ENTRY_LOOKUP` | The handler checks an index into the sixteen entry ring populated by outgoing chat and forwards the stored text if present. |
| StoC | `0x0107` (263) | `GADGET_TABLE_ENTRY_WRITE` | The handler grows the gadget table as needed and stores two values, a byte and optional wide text in the indexed record. |
| StoC | `0x0108` (264) | `GADGET_TABLE_ENTRY_MARK` | The handler ensures the indexed gadget record exists and sets its second field to one. The meaning of the marker remains unresolved. |
| StoC | `0x010F` (271) | `PROP_COLOR_UPDATE` | A nonzero color ID goes through the color lookup before the prop update. Zero takes the alternate path. |
| StoC | `0x0112` (274) | `GADGET_COLOR_UPDATE` | The client resolves a gadget and conditionally updates its visual data. A nonzero color ID selects a palette entry for the texture update. |
| StoC | `0x0113` (275) | `GADGET_TEXT_UPDATE` | The client verifies the agent is a gadget and copies the supplied wide text into its record. |
| StoC | `0x0114` (276) | `GADGET_TEAM_TOKEN` | The handler selects a gadget and the client validates the incoming team token before applying a conditional update. |
| StoC | `0x0115` (277) | `GADGET_FLAGS_UPDATE` | The handler replaces gadget flags, selects a visual update from the new flags and checks for a change in a separate flag. |
| StoC | `0x0116` (278) | `GUILD_ALLIANCE_RANK_DATA` | The handler looks up a guild, forwards its data to the alliance routine and identifies the rank in its diagnostic. |
| StoC | `0x011B` (283) | `TOWN_ALLIANCE_LIST_SORT` | The client updates list state and sorts the same town alliance array populated by the object handler, then posts a notification. |
| StoC | `0x011D` (285) | `PLAYER_GUILD_RANK_UPDATE` | The handler stores the incoming value in the player guild rank field and forwards it to a notification. |
| StoC | `0x011E` (286) | `GUILD_QUALIFIER_POINTS_UPDATE` | The handler updates the indexed guild's qualifier points and notifies the client if the index matches the player's guild. |
| StoC | `0x0124` (292) | `GUILD_INVITATION_REMOVE` | The client matches a four word key and invitation type in the invitation list. A match clears the slot and decrements the count for that type. |
| StoC | `0x0125` (293) | `GUILD_RANK_UPDATE` | The client writes the rank on the indexed guild record and conditionally notifies the player's guild. This field is separate from the player's rank within the guild. |
| StoC | `0x012F` (303) | `CONDITIONAL_CHAT_LOG_ENTRY` | The handler copies two text fields. A nonempty first field causes it to format a message and pass it to the coded chat log routine. |
| StoC | `0x0130` (304) | `GUILD_RATING_UPDATE` | The client writes the rating on the indexed guild record. The notification is conditional on the player's guild index. |
| StoC | `0x0131` (305) | `PLAYER_GUILD_STATE_RESET` | The client clears the player guild index, hall key, announcement, author and player rank before notifying listeners. |
| StoC | `0x0132` (306) | `GUILD_TRANSACTION_RESULT` | The handler forwards two packet values through the same result notification that guild transaction callers use for local validation failures. |
| StoC | `0x0133` (307) | `GUILD_MAP_TRANSFER_VALUE_UPDATE` | Zero clears a guild context value. Other updates retain the greater value. The client copies it into both immediate and pending map transition records. |
| StoC | `0x0136` (310) | `BOOK_WINDOW_VALUE_NOTIFICATION` | The book window handles this event, checks the supplied value and performs a lookup when it is nonzero. |
| StoC | `0x0137` (311) | `BOOK_WINDOW_TOGGLE` | The game view finds or creates the book window and forwards both values. The controller closes the current book on a matching ID or loads the requested book. |
| StoC | `0x013B` (315) | `ITEM_FILE_DEFINITION_ENTRY` | The item file table routine processes an indexed file definition from the packet and tracks the entry in its collection. |
| StoC | `0x013C` (316) | `WEAPON_SET_SWAP_CANCEL_NOTIFICATION` | For one status value the handler reports a cancellation with the second packet field to the weapon bar. |
| StoC | `0x0142` (322) | `INVENTORY_RELEASE` | The client looks up the inventory by key, clears the active reference if it matches and releases the inventory and its entries. |
| StoC | `0x0149` (329) | `INVENTORY_SLOT_ARRAY_RESIZE` | After validating both input references, the client resizes the slot array, preserves entries that fit and clears any new slots. |
| StoC | `0x0151` (337) | `INVENTORY_REFERENCE_UPDATE` | The handler looks up an optional entry, then stores the resolved reference or a null value in the selected inventory. |
| StoC | `0x0152` (338) | `INVENTORY_ITEM_SWAP` | The handler resolves two items. The inventory routine takes each item out of its original location and puts it in the other location. |
| StoC | `0x0155` (341) | `ITEM_FIELD_SET` | The handler passes an item ID and a supplied value to the item setter, then notifies the client. The field meaning is unresolved. |
| StoC | `0x0156` (342) | `ITEM_FIELD_CLEAR` | The handler calls the same item setter as 341 with zero and notifies the client when the item exists. |
| StoC | `0x0157` (343) | `ITEM_TIMED_RECORD_APPEND` | The item handler appends three supplied values and a timestamp calculated by subtracting the supplied interval from the client clock. |
| StoC | `0x0158` (344) | `ITEM_MARKET_ENTRY_UPDATE` | The market routine selects an entry by index, stores the incoming value and issues a notification. |
| StoC | `0x015B` (347) | `CHARACTER_CREATION_MATCH_NOTIFICATION` | The handler sends a value to an event handled by character creation only when both supplied values are equal and nonzero. |
| StoC | `0x015C` (348) | `EQUIPMENT_SPECIFICATION_UPDATE` | The handler copies a counted list into equipment state and calls the equipment specification routine. |
| StoC | `0x015E` (350) | `ITEM_FILE_REFERENCE` | The item handler checks a file ID, reports the type on failure and forwards the file reference with the item data. |
| StoC | `0x0168` (360) | `AGENT_VIEW_LINK_QUEUE` | The client looks up the second ID and queues the ID pair in separate lists for character and gadget views. |
| StoC | `0x0169` (361) | `ITEM_UPGRADE_DIALOG_OPEN` | The view builds the dialog parameters from stored state and opens the inventory upgrade window, replacing an existing instance. |
| StoC | `0x016A` (362) | `ITEM_UPGRADE_FOLLOW_UP` | The view saves the second event value and invokes the item upgrade routine with stored IDs. That routine checks the upgrade item before submitting a request. |
| StoC | `0x016B` (363) | `ITEM_UPGRADE_DIALOG_DISMISS` | The view looks up the same inventory upgrade window and closes it if the frame passes its state check. |
| StoC | `0x0172` (370) | `TOURNAMENT_ENTRY_REMOVAL` | The tournament routine clears the selected entry and decrements the collection count. |
| StoC | `0x0173` (371) | `TOURNAMENT_STATE_RESET` | The tournament routine looks up an entry, clears its state and notifies the client. |
| StoC | `0x0174` (372) | `TOURNAMENT_TIMED_RECORD` | The handler assembles a record, computes a time value against the client clock and passes the result to the tournament manager. |
| StoC | `0x0175` (373) | `TOURNAMENT_LIST_APPEND` | The tournament routine populates a record, appends it to a list and increments its count. |
| StoC | `0x0176` (374) | `TOURNAMENT_LIST_REMOVE` | The client locates a tournament entry by ID and optional secondary key, releases it and compacts the list. |
| StoC | `0x0177` (375) | `TOURNAMENT_LIST_UPDATE` | The handler finds an existing tournament entry, updates two numeric fields and a bounded string, then notifies listeners. |
| StoC | `0x0178` (376) | `TOURNAMENT_RECORD_BUFFER_APPEND` | The handler builds a record containing numeric fields and two bounded strings and appends it to the collection consumed by tournament reindexing. |
| StoC | `0x0179` (377) | `TOURNAMENT_LIST_REINDEX` | The tournament routine uses the incoming selection to rebuild a list, updates entry positions and posts a notification. |
| StoC | `0x0181` (385) | `MISSION_CLOCK_VALUE_UPDATE` | The handler clears the flag set during clock initialization and replaces the same field that stores the initial time reference. |
| StoC | `0x0182` (386) | `MISSION_CLOCK_TEXT_AND_FLAG` | The handler replaces the clock text, changes one flag and sends the same display event as the mission clock initializer. |
| StoC | `0x0183` (387) | `MISSION_CONFIG_SCALAR_ENTRY` | The mission configuration routine stores a single value in a new entry and links it into the configuration collection. |
| StoC | `0x0184` (388) | `MISSION_CONFIG_TEXT_ENTRY` | The parallel configuration routine copies a bounded wide string into the entry before linking it. |
| StoC | `0x018C` (396) | `CHAPTER_SELECTION_WINDOW` | When the window is absent, the view creates it and forwards the value. Its controller populates the chapter dropdown and uses the supplied selection to rebuild the list. |
| StoC | `0x0192` (402) | `MISSION_FEAT_RECORD_UPDATE` | The mission feat routine constructs a composite key and looks up or creates a record for the incoming data. |
| StoC | `0x0193` (403) | `MISSION_FEAT_STATE_AND_TIMESTAMP` | The handler looks up a mission feat by the same composite key, sets its state, records the time and posts a notification when found. |
| StoC | `0x019A` (410) | `CHARACTER_MAP_AND_DISTRICT_STATE` | The client sets the player number, district, language and observer map fields. A branch also sets the current map ID and type. |
| StoC | `0x019B` (411) | `NETWORK_GRAPH_SAMPLE_PAIR` | The client stores two sample values together. The network graph reads both through a shared getter. Their units are unconfirmed. |
| StoC | `0x019C` (412) | `SOUND_PARAMETER_PRESET` | The handler uses a bounded index to look up a pair of values and forwards them to the key value routine used by sound initialization and sound scripts. |
| StoC | `0x019D` (413) | `SHARED_UI_FRAME_REQUEST` | The handler passes an inline payload to a UI event. The receiving frame creates a child when the supplied pointer is nonzero. The same handler serves both IDs. |
| StoC | `0x019E` (414) | `OBSERVER_MATCH_LIST_ENTRY` | The observer routine allocates and links a record in the character's observer match collection. |
| StoC | `0x01A3` (419) | `MISSION_PROGRESS_ENTRY_UPDATE` | The handler looks up an indexed progress entry, replaces its values and notifies the mission progress display with the entry identifier. |
| StoC | `0x01A6` (422) | `MAP_CHANGE_IMMEDIATE_OR_PENDING` | Depending on character world state the client stores a pending transition or applies the new map ID and explorable state through the map change routine. |
| StoC | `0x01A7` (423) | `MISSION_SCORE_ENTRY_UPDATE` | The mission score routine populates an indexed entry from the packet fields and the handler announces the update. |
| StoC | `0x01A8` (424) | `MISSION_SCORE_ENTRY_REMOVE` | The handler uses the same score collection, clears the indexed slot and announces the index. |
| StoC | `0x01A9` (425) | `MISSION_SCORE_TIMER_RESUME` | For a timed score entry with a stored elapsed value, the client converts it to a running timestamp. Already running entries only report elapsed time locally. |
| StoC | `0x01AC` (428) | `CHARACTER_SUMMARY_MAP_INPUT` | The client stores a value in character state. The summary builder reads it on the branch that resolves the observer map ID. |
| StoC | `0x01AD` (429) | `MISSION_TEAM_ACCOUNT_PARTY_DETAILS` | The team routine requires an account party and stores two values and a bounded string on its detail record. |
| StoC | `0x01B0` (432) | `CHARACTER_TEXT_BUFFER_APPEND` | The handler appends wide text to the character buffer that two display handlers terminate, forward and release. |
| StoC | `0x01B1` (433) | `DISTRICT_NUMBER_UPDATE` | The handler replaces the character's district number and passes the new value to a notification. |
| StoC | `0x01B3` (435) | `PARTY_SELECTION_UPDATE` | The party client resolves a default or indexed party and stores the selected reference. A second field controls the notification. |
| StoC | `0x01B4` (436) | `PARTY_INDEXED_ENTRY` | The party routine copies the incoming fields into a record and stores it at the supplied index. |
| StoC | `0x01B5` (437) | `PARTY_BATTLE_LIST_CLEAR` | The handler releases each populated record and resets the list that the battle guide indexes when displaying a selected battle. |
| StoC | `0x01B6` (438) | `PARTY_BATTLE_LIST_ENTRY_ADD` | The client allocates a party battle record with text and numeric fields and inserts it into an indexed slot. |
| StoC | `0x01B7` (439) | `PARTY_BATTLE_GUIDE_REFRESH` | The event reaches the battle guide, refreshes the list controls and checks whether a child frame should close. |
| StoC | `0x01B8` (440) | `PARTY_BATTLE_LIST_ENTRY_REMOVE` | The handler clears an indexed slot in the same party battle list, releases the record and notifies listeners. |
| StoC | `0x01B9` (441) | `CONDITIONAL_TEXT_NOTIFICATION` | The handler resolves a text entry, sends it to the coded chat log when available and posts a separate notification with the incoming selection. |
| StoC | `0x01CC` (460) | `PARTY_PLAYER_APPEND` | The client appends a player to the selected party, stores the login number and initializes the connected and ticked flags. |
| StoC | `0x01CD` (461) | `PARTY_PLAYER_STATE_THIRD_BIT_CLEAR` | The handler locates a party member by login number and clears the third state bit. Its gameplay meaning is unconfirmed. |
| StoC | `0x01CE` (462) | `PARTY_PLAYER_STATE_THIRD_BIT_SET` | The paired handler locates a party member by login number and sets the third state bit. Its gameplay meaning is unconfirmed. |
| StoC | `0x01D4` (468) | `PARTY_ASSEMBLY_COMPLETE` | The party routine checks the pending party ID, installs the assembled record and clears the pending reference. |
| StoC | `0x01D5` (469) | `SHARED_UI_FRAME_REQUEST` | The handler passes an inline payload to a UI event. The receiving frame creates a child when the supplied pointer is nonzero. The same handler serves both IDs. |
| StoC | `0x01D6` (470) | `OBSERVED_PARTIES_HUD_UPDATE` | The handler sets a party flag and emits a notification handled by the observed parties display. The display checks for a missing child frame and creates it when needed. |
| StoC | `0x01E2` (482) | `PARTY_SEARCH_SIZE_AND_HERO_COUNT` | The client writes the party size and hero count on an existing search entry and sends a size change notification. |
| StoC | `0x01E3` (483) | `PARTY_SEARCH_TYPE_AND_HARD_MODE` | The handler compares search type and hard mode separately and reports only the fields that changed. |
| StoC | `0x01E4` (484) | `PARTY_PROMPT_BY_ID` | The handler resolves a value by ID and includes both in the same party prompt event used by the text lookup path. |
| StoC | `0x01E5` (485) | `PARTY_PROMPT_INLINE_DATA` | The handler forwards a pointer to inline packet data in the party prompt event. It clears the same state bit as the ID and text lookup paths. |
| StoC | `0x01E6` (486) | `PARTY_PROMPT_TEXT_LOOKUP` | The party routine clears a pending flag, looks up text by the incoming index and includes it in a prompt event. |
| StoC | `0x01E7` (487) | `PARTY_TEXT_NOTIFICATION` | The party routine translates an incoming text index and emits an event distinct from the prompt used by 486. |

For incoming records, the review followed the registered handler and checked the state change, diagnostic or directly called routine. For outgoing records, it matched the header assignment to the record builder and traced the caller's checks. A label that describes fields alone leaves the action unspecified. No live traffic or server behavior was tested.

### Public names and native checks for the remaining 13 records

The [send table](https://github.com/544449/eden/blob/a40ce01e5e96d4bb3599d40e9cf0ebcbaad376ba/crates/eden-network/src/game/send_table.rs) and [receive table](https://github.com/544449/eden/blob/a40ce01e5e96d4bb3599d40e9cf0ebcbaad376ba/crates/eden-network/src/game/table.rs) supply eight candidate names and five generic identifiers. The [opcode definitions](https://github.com/544449/eden/blob/a40ce01e5e96d4bb3599d40e9cf0ebcbaad376ba/crates/eden-network/src/game/opcode.rs) describe the five guild commands as encoder-only in that implementation.

Ghidra confirms the ID, direction and format of each selected row in the executable identified above. The comparison includes descriptor values copied during initialization for CtoS 55, 84 and 97. The counts below exclude the header. Matching formats alone cannot establish gameplay meaning, so these rows stay separate from the 209 client behavior labels.

| Direction | ID | Public label | Fields | Independent client evidence |
|---|---:|---|---:|---|
| CtoS | 55 | `CharMsg55` | 3 | Generic character identifier. The rename command belongs to another channel. |
| CtoS | 84 | `CharMsg84` | 7 | Generic character identifier. Two fields share one descriptor and the next five share another. |
| CtoS | 97 | `CharMsg97` | 1 | Generic character identifier. One string field. |
| CtoS | 110 | `ItemMsg110` | 2 | Generic item identifier. Same field layout as 111. |
| CtoS | 111 | `ItemMsg111` | 2 | Generic item identifier. Same field layout as 110. |
| CtoS | 179 | `RequestDemote` | 2 | Guild transaction 1 targets rank 4. |
| CtoS | 180 | `RequestDesignateLeader` | 2 | Guild transaction 2 targets rank 3 or 4. |
| CtoS | 184 | `RequestKickGuest` | 2 | Guild transaction 11 targets rank 2. The rank check alone does not establish guest status. |
| CtoS | 186 | `RequestKickMember` | 2 | Guild transaction 13 targets a lower rank of 3 or 4. |
| CtoS | 189 | `RequestPromote` | 2 | Guild transaction 16 targets rank 3. |
| StoC | 22 | `PromotionWarning` | 1 | The handler forwards the payload to the UI. No specific warning display was confirmed. |
| StoC | 364 | `UpgradeEnd` | 0 | A distinct event carries no data. The public table supplies only a count. |
| StoC | 365 | `UpgradeRemove` | 1 | A distinct event carries one value. The handler alone does not identify what is removed. |

#### Guild roster commands

The five commands below each have a separate confirmation prompt. The client submits the selected name and a transaction ID, then matches the result by ID. Each command selects a distinct success message. The history window displays text supplied with the event. Neither that display path nor the message references establish which action the player confirmed.

| CtoS ID | Local rank in the menu | Selected rank in the menu |
|---|---|---|
| 179 | 5 | 4 |
| 180 | 5 | Greater than 2 and below the local rank |
| 184 | At least 4 | 2 |
| 186 | At least 4 | 3 or 4 and below the local rank |
| 189 | At least 4 | 3 |

#### Unconfirmed game requests

No game sender was confirmed for CtoS 55, 84, 97, 110 or 111 in the two submission routines reviewed. The character rename request with ID 55 uses the authentication channel. Its name cannot be transferred to game ID 55. The absence of a confirmed sender does not establish that any of these IDs is unused.

#### Historical CtoS comparison

Ghidra review covered the reference executable and eight other distinct client binaries. PE timestamps place two in 2024 and six in 2026, five earlier and one later than the reference. These dates describe the binaries and do not establish deployment dates.

| Reference CtoS ID | 2024 candidate ID | Other 2026 IDs | Fields after header |
|---:|---:|---:|---:|
| 55 | 53 | 55 | 3 |
| 84 | 82 | 84 | 7 |
| 97 | 95 | 97 | 1 |
| 110 | 108 | 110 | 2 |
| 111 | 109 | 111 | 2 |

Within reference IDs 16 through 115, the 96 comparable registration layouts match both 2024 binaries after subtracting two from the reference ID. The six other 2026 binaries match without a shift. This comparison accounts for descriptor values copied during initialization. As a separate check, 86 directly identified request headers in that range retain the same relative order in the client code across all nine binaries.

The five candidate positions lack a confirmed game sender in the paths reviewed across these builds. Their layouts establish continuity but do not distinguish an obsolete request from one built elsewhere. In particular, 110 and 111 have identical field layouts. Their individual historical assignments rely on position, not a distinguishing field or observed action.

#### UI notifications

All three events below reach the default branch of the main game view. As a cross-check, the same dispatch table routes StoC 361, 362 and 363 to three distinct item upgrade branches. The main view registers for the event from 365, but that registration alone does not establish its purpose. Other consumers may exist.

The table describes what reaches the UI, not the full network payload.

| StoC ID | Data passed to the UI |
|---|---|
| 22 | A reference to the data immediately after the header |
| 364 | No event data |
| 365 | One copied 32-bit value |

## Evidence and limits

The table scan grouped records by descriptor structure and checked incoming handler references. A second pass followed the registration calls and checked their group lengths. Both passes returned the same 23 groups and the same set of IDs. Seven records have separately initialized counts. The group lengths include them.

The label columns use the [Py4GW and legacy dictionaries](packet-opcodes.md#sources-and-interpretation) at Py4GW revision `df296a90d84c88341629a962a14b3a34c62c2518`. A dash means that source has no label for the ID. Two dashes mean the record is unnamed. Where the legacy source declares multiple names, both are shown.

The earlier label reference includes six direction and header pairs outside this native set. They remain in that reference for comparison.

- CtoS outside this build: `0x0076`.
- StoC outside this build: `0x004F`, `0x0055`, `0x007F`, `0x014A`, `0x01DB`.

## Client to server

| Hex | Decimal | Py4GW label | Legacy label |
|---|---:|---|---|
| `0x0000` | 0 | `TRADE_ACKNOWLEDGE` | `GAME_CMSG_TRADE_ACKNOWLEDGE` |
| `0x0001` | 1 | `TRADE_CANCEL` | `GAME_CMSG_TRADE_CANCEL` |
| `0x0002` | 2 | `TRADE_ADD_ITEM` | `GAME_CMSG_TRADE_ADD_ITEM` |
| `0x0003` | 3 | `TRADE_SEND_OFFER` | `GAME_CMSG_TRADE_SEND_OFFER` |
| `0x0004` | 4 | — | — |
| `0x0005` | 5 | `TRADE_REMOVE_ITEM` | `GAME_CMSG_TRADE_REMOVE_ITEM` |
| `0x0006` | 6 | `TRADE_CANCEL_OFFER` | `GAME_CMSG_TRADE_CANCEL_OFFER` |
| `0x0007` | 7 | `TRADE_ACCEPT` | `GAME_CMSG_TRADE_ACCEPT` |
| `0x0008` | 8 | `DISCONNECT` | `GAME_CMSG_DISCONNECT` |
| `0x0009` | 9 | `PING_REPLY` | `GAME_CMSG_PING_REPLY` |
| `0x000A` | 10 | — | — |
| `0x000B` | 11 | — | `GAME_CMSG_HEARTBEAT` |
| `0x000C` | 12 | `HEARTBEAT` | `GAME_CMSG_PING_REQUEST` |
| `0x000D` | 13 | `PING_REQUEST` | `GAME_CMSG_ATTRIBUTE_DECREASE` |
| `0x000E` | 14 | `ATTRIBUTE_DECREASE` | `GAME_CMSG_ATTRIBUTE_INCREASE` |
| `0x000F` | 15 | `ATTRIBUTE_INCREASE` | `GAME_CMSG_ATTRIBUTE_LOAD` |
| `0x0010` | 16 | `ATTRIBUTE_LOAD` | `GAME_CMSG_QUEST_ABANDON` |
| `0x0011` | 17 | `QUEST_ABANDON` | `GAME_CMSG_QUEST_REQUEST_INFOS` |
| `0x0012` | 18 | `QUEST_REQUEST_INFOS` | — |
| `0x0013` | 19 | — | — |
| `0x0014` | 20 | — | `GAME_CMSG_HERO_BEHAVIOR` |
| `0x0015` | 21 | `HERO_BEHAVIOR` | `GAME_CMSG_HERO_LOCK_TARGET` |
| `0x0016` | 22 | `HERO_LOCK_TARGET` | — |
| `0x0017` | 23 | — | — |
| `0x0018` | 24 | — | `GAME_CMSG_HERO_SKILL_TOGGLE` |
| `0x0019` | 25 | `HERO_SKILL_TOGGLE` | `GAME_CMSG_HERO_FLAG_SINGLE` |
| `0x001A` | 26 | `HERO_FLAG_SINGLE` | `GAME_CMSG_HERO_FLAG_ALL` |
| `0x001B` | 27 | `HERO_FLAG_ALL` | `GAME_CMSG_HERO_USE_SKILL` |
| `0x001C` | 28 | `HERO_USE_SKILL` | — |
| `0x001D` | 29 | — | `GAME_CMSG_HERO_ADD` |
| `0x001E` | 30 | `HERO_ADD` | `GAME_CMSG_HERO_KICK` |
| `0x001F` | 31 | `HERO_KICK` | — |
| `0x0020` | 32 | — | — |
| `0x0021` | 33 | — | — |
| `0x0022` | 34 | — | `GAME_CMSG_TARGET_CALL` |
| `0x0023` | 35 | `TARGET_CALL` | — |
| `0x0024` | 36 | — | `GAME_CMSG_PING_WEAPON_SET` |
| `0x0025` | 37 | `PING_WEAPON_SET` | `GAME_CMSG_ATTACK_AGENT` |
| `0x0026` | 38 | `ATTACK_AGENT` | — |
| `0x0027` | 39 | — | `GAME_CMSG_CANCEL_MOVEMENT` |
| `0x0028` | 40 | `CANCEL_MOVEMENT` | `GAME_CMSG_DROP_BUFF` |
| `0x0029` | 41 | `DROP_BUFF` | — |
| `0x002A` | 42 | — | `GAME_CMSG_DRAW_MAP` |
| `0x002B` | 43 | `DRAW_MAP` | `GAME_CMSG_DROP_ITEM` |
| `0x002C` | 44 | `DROP_ITEM` | — |
| `0x002E` | 46 | — | `GAME_CMSG_DROP_GOLD` |
| `0x002F` | 47 | `DROP_GOLD` | `GAME_CMSG_EQUIP_ITEM` |
| `0x0030` | 48 | `EQUIP_ITEM` | — |
| `0x0031` | 49 | — | — |
| `0x0032` | 50 | — | `GAME_CMSG_INTERACT_PLAYER` |
| `0x0033` | 51 | `INTERACT_PLAYER` | — |
| `0x0034` | 52 | — | `GAME_CMSG_DEPOSIT_FACTION` |
| `0x0035` | 53 | `DEPOSIT_FACTION` | — |
| `0x0036` | 54 | — | — |
| `0x0037` | 55 | — | — |
| `0x0038` | 56 | — | `GAME_CMSG_INTERACT_LIVING` |
| `0x0039` | 57 | `INTERACT_LIVING` | — |
| `0x003A` | 58 | — | `GAME_CMSG_SEND_DIALOG` |
| `0x003B` | 59 | `SEND_DIALOG` | — |
| `0x003C` | 60 | — | — |
| `0x003D` | 61 | `MOVE_TO_COORD_WITH_DIR` | `GAME_CMSG_MOVE_TO_COORD` |
| `0x003E` | 62 | `MOVE_TO_COORD` | `GAME_CMSG_INTERACT_ITEM` |
| `0x003F` | 63 | `INTERACT_ITEM` | `GAME_CMSG_ROTATE_PLAYER` |
| `0x0040` | 64 | `ROTATE_PLAYER` | `GAME_CMSG_CHANGE_SECOND_PROFESSION` |
| `0x0041` | 65 | `CHANGE_SECOND_PROFESSION` | — |
| `0x0042` | 66 | — | — |
| `0x0043` | 67 | — | — |
| `0x0044` | 68 | — | — |
| `0x0045` | 69 | `ORDER_STORE_PREFS` | `GAME_CMSG_USE_SKILL` |
| `0x0046` | 70 | `USE_SKILL` | `GAME_CMSG_LAST_POS_BEFORE_MOVE_CANCELED` |
| `0x0047` | 71 | `LAST_POS_BEFORE_MOVE_CANCELED` | — |
| `0x0048` | 72 | — | `GAME_CMSG_TRADE_INITIATE` |
| `0x0049` | 73 | `TRADE_INITIATE` | `GAME_CMSG_BUY_MATERIALS` |
| `0x004A` | 74 | `BUY_MATERIALS` | — |
| `0x004B` | 75 | — | `GAME_CMSG_REQUEST_QUOTE` |
| `0x004C` | 76 | `REQUEST_QUOTE` | `GAME_CMSG_TRANSACT_ITEMS` |
| `0x004D` | 77 | `TRANSACT_ITEMS` | — |
| `0x004E` | 78 | — | `GAME_CMSG_UNEQUIP_ITEM` |
| `0x004F` | 79 | `UNEQUIP_ITEM` | — |
| `0x0050` | 80 | — | `GAME_CMSG_INTERACT_GADGET` |
| `0x0051` | 81 | `INTERACT_GADGET` | — |
| `0x0052` | 82 | — | `GAME_CMSG_OPEN_CHEST` |
| `0x0053` | 83 | `OPEN_CHEST` | — |
| `0x0054` | 84 | — | — |
| `0x0055` | 85 | — | — |
| `0x0056` | 86 | — | `GAME_CMSG_EQUIP_VISIBILITY` |
| `0x0057` | 87 | `EQUIP_VISIBILITY` | `GAME_CMSG_TITLE_DISPLAY` |
| `0x0058` | 88 | `TITLE_DISPLAY` | `GAME_CMSG_TITLE_HIDE` |
| `0x0059` | 89 | `TITLE_HIDE` | — |
| `0x005A` | 90 | — | — |
| `0x005B` | 91 | — | `GAME_CMSG_SKILLBAR_SKILL_SET` |
| `0x005C` | 92 | `SKILLBAR_SKILL_SET` | `GAME_CMSG_SKILLBAR_LOAD` |
| `0x005D` | 93 | `SKILLBAR_LOAD` | `GAME_CMSG_SKILLBAR_SKILL_REPLACE` |
| `0x005E` | 94 | `SKILLBAR_SKILL_REPLACE` | — |
| `0x005F` | 95 | — | `GAME_CMSG_CHAR_CREATION_CHANGE_PROF` |
| `0x0060` | 96 | `CHAR_CREATION_CHANGE_PROF` | — |
| `0x0061` | 97 | — | — |
| `0x0062` | 98 | — | `GAME_CMSG_SKIP_CINEMATIC` |
| `0x0063` | 99 | `SKIP_CINEMATIC` | `GAME_CMSG_SEND_CHAT_MESSAGE` |
| `0x0064` | 100 | `SEND_CHAT_MESSAGE` | — |
| `0x0065` | 101 | — | — |
| `0x0066` | 102 | — | — |
| `0x0067` | 103 | — | — |
| `0x0068` | 104 | — | `GAME_CMSG_ITEM_DESTROY` |
| `0x0069` | 105 | `ITEM_DESTROY` | — |
| `0x006A` | 106 | — | — |
| `0x006B` | 107 | — | `GAME_CMSG_ITEM_IDENTIFY` |
| `0x006C` | 108 | `ITEM_IDENTIFY` | `GAME_CMSG_TOME_UNLOCK_SKILL` |
| `0x006D` | 109 | `TOME_UNLOCK_SKILL` | — |
| `0x006E` | 110 | — | — |
| `0x006F` | 111 | — | — |
| `0x0070` | 112 | — | — |
| `0x0071` | 113 | — | `GAME_CMSG_ITEM_MOVE` |
| `0x0072` | 114 | `ITEM_MOVE` | `GAME_CMSG_ITEM_ACCEPT_ALL` |
| `0x0073` | 115 | `ITEM_ACCEPT_ALL` | — |
| `0x0074` | 116 | — | `GAME_CMSG_ITEM_SPLIT_STACK` |
| `0x0075` | 117 | `ITEM_SPLIT_STACK` | — |
| `0x0077` | 119 | `ITEM_SALVAGE_SESSION_OPEN` | `GAME_CMSG_ITEM_SALVAGE_SESSION_CANCEL` |
| `0x0078` | 120 | `ITEM_SALVAGE_SESSION_CANCEL` | `GAME_CMSG_ITEM_SALVAGE_SESSION_DONE` |
| `0x0079` | 121 | `ITEM_SALVAGE_SESSION_DONE` | `GAME_CMSG_ITEM_SALVAGE_MATERIALS` |
| `0x007A` | 122 | `ITEM_SALVAGE_MATERIALS` | `GAME_CMSG_ITEM_SALVAGE_UPGRADE` |
| `0x007B` | 123 | `ITEM_SALVAGE_UPGRADE` | `GAME_CMSG_ITEM_CHANGE_GOLD` |
| `0x007C` | 124 | `ITEM_CHANGE_GOLD` | — |
| `0x007D` | 125 | — | `GAME_CMSG_ITEM_USE` |
| `0x007E` | 126 | `ITEM_USE` | — |
| `0x007F` | 127 | — | — |
| `0x0080` | 128 | — | — |
| `0x0081` | 129 | — | — |
| `0x0082` | 130 | — | — |
| `0x0083` | 131 | — | `GAME_CMSG_CHANGE_EQUIPPED_ITEM_COLOR` |
| `0x0084` | 132 | `ITEM_UPDATE_EQUIPPED_COLOR` | — |
| `0x0085` | 133 | — | — |
| `0x0086` | 134 | — | — |
| `0x0087` | 135 | — | `GAME_CMSG_INSTANCE_LOAD_REQUEST_SPAWN` |
| `0x0088` | 136 | `INSTANCE_LOAD_REQUEST_SPAWN` | `GAME_CMSG_CHAR_CREATION_REQUEST_PLAYER` |
| `0x0089` | 137 | `CHAR_CREATION_REQUEST_PLAYER` | `GAME_CMSG_CHAR_CREATION_REQUEST_ARMORS` |
| `0x008A` | 138 | `CHAR_CREATION_REQUEST_ARMORS` | `GAME_CMSG_CHAR_CREATION_CONFIRM` |
| `0x008B` | 139 | `CHAR_CREATION_CONFIRM` | — |
| `0x008C` | 140 | — | — |
| `0x008D` | 141 | — | — |
| `0x008E` | 142 | — | — |
| `0x008F` | 143 | — | `GAME_CMSG_INSTANCE_LOAD_REQUEST_PLAYERS` |
| `0x0090` | 144 | `INSTANCE_LOAD_REQUEST_PLAYERS` | `GAME_CMSG_INSTANCE_LOAD_REQUEST_ITEMS` |
| `0x0091` | 145 | `INSTANCE_LOAD_REQUEST_ITEMS` | — |
| `0x0092` | 146 | — | — |
| `0x0093` | 147 | — | — |
| `0x0094` | 148 | — | — |
| `0x0095` | 149 | — | — |
| `0x0096` | 150 | — | — |
| `0x0098` | 152 | — | — |
| `0x0099` | 153 | — | — |
| `0x009A` | 154 | — | `GAME_CMSG_PARTY_SET_DIFFICULTY` |
| `0x009B` | 155 | `PARTY_SET_DIFFICULTY` | `GAME_CMSG_PARTY_ACCEPT_INVITE` |
| `0x009C` | 156 | `PARTY_ACCEPT_INVITE` | `GAME_CMSG_PARTY_ACCEPT_CANCEL` |
| `0x009D` | 157 | `PARTY_ACCEPT_CANCEL` | `GAME_CMSG_PARTY_ACCEPT_REFUSE` |
| `0x009E` | 158 | `PARTY_ACCEPT_REFUSE` | `GAME_CMSG_PARTY_INVITE_NPC` |
| `0x009F` | 159 | `PARTY_INVITE_NPC` | `GAME_CMSG_PARTY_INVITE_PLAYER` |
| `0x00A0` | 160 | `PARTY_INVITE_PLAYER` | `GAME_CMSG_PARTY_INVITE_PLAYER_NAME` |
| `0x00A1` | 161 | `PARTY_INVITE_PLAYER_NAME` | `GAME_CMSG_PARTY_LEAVE_GROUP` |
| `0x00A2` | 162 | `PARTY_LEAVE_GROUP` | `GAME_CMSG_PARTY_CANCEL_ENTER_CHALLENGE` |
| `0x00A3` | 163 | `PARTY_CANCEL_ENTER_CHALLENGE` | — |
| `0x00A4` | 164 | — | `GAME_CMSG_PARTY_ENTER_CHALLENGE` |
| `0x00A5` | 165 | `PARTY_ENTER_CHALLENGE` | — |
| `0x00A6` | 166 | — | `GAME_CMSG_PARTY_RETURN_TO_OUTPOST` |
| `0x00A7` | 167 | `PARTY_RETURN_TO_OUTPOST` | `GAME_CMSG_PARTY_KICK_NPC` |
| `0x00A8` | 168 | `PARTY_KICK_NPC` | `GAME_CMSG_PARTY_KICK_PLAYER` |
| `0x00A9` | 169 | `PARTY_KICK_PLAYER` | `GAME_CMSG_PARTY_SEARCH_SEEK` |
| `0x00AA` | 170 | `PARTY_SEARCH_SEEK` | `GAME_CMSG_PARTY_SEARCH_CANCEL` |
| `0x00AB` | 171 | `PARTY_SEARCH_CANCEL` | `GAME_CMSG_PARTY_SEARCH_REQUEST_JOIN` |
| `0x00AC` | 172 | `PARTY_SEARCH_REQUEST_JOIN` | `GAME_CMSG_PARTY_SEARCH_REQUEST_REPLY` |
| `0x00AD` | 173 | `PARTY_SEARCH_REQUEST_REPLY` | `GAME_CMSG_PARTY_SEARCH_TYPE` |
| `0x00AE` | 174 | `PARTY_SEARCH_TYPE` | `GAME_CMSG_PARTY_READY_STATUS` |
| `0x00AF` | 175 | `PARTY_READY_STATUS` | `GAME_CMSG_PARTY_ENTER_GUILD_HALL` |
| `0x00B0` | 176 | `PARTY_ENTER_GUILD_HALL` | `GAME_CMSG_PARTY_TRAVEL` |
| `0x00B1` | 177 | `PARTY_TRAVEL` | `GAME_CMSG_PARTY_LEAVE_GUILD_HALL` |
| `0x00B2` | 178 | `PARTY_LEAVE_GUILD_HALL` | — |
| `0x00B3` | 179 | — | — |
| `0x00B4` | 180 | — | — |
| `0x00B5` | 181 | — | — |
| `0x00B6` | 182 | — | — |
| `0x00B7` | 183 | — | — |
| `0x00B8` | 184 | — | — |
| `0x00B9` | 185 | — | — |
| `0x00BA` | 186 | — | — |
| `0x00BB` | 187 | — | — |
| `0x00BC` | 188 | — | — |
| `0x00BD` | 189 | — | — |
| `0x00BE` | 190 | — | — |
| `0x00BF` | 191 | — | — |
| `0x00C0` | 192 | — | — |
| `0x00C1` | 193 | `TRAVEL_INIT` | — |

## Server to client

| Hex | Decimal | Py4GW label | Legacy label |
|---|---:|---|---|
| `0x0000` | 0 | `TRADE_REQUEST` | `GAME_SMSG_TRADE_REQUEST` |
| `0x0001` | 1 | `TRADE_TERMINATE` | `GAME_SMSG_TRADE_TERMINATE` |
| `0x0002` | 2 | `TRADE_CHANGE_OFFER` | `GAME_SMSG_TRADE_CHANGE_OFFER` |
| `0x0003` | 3 | `TRADE_RECEIVE_OFFER` | `GAME_SMSG_TRADE_RECEIVE_OFFER` |
| `0x0004` | 4 | `TRADE_ADD_ITEM` | `GAME_SMSG_TRADE_ADD_ITEM` |
| `0x0005` | 5 | `TRADE_ACKNOWLEDGE` | `GAME_SMSG_TRADE_ACKNOWLEDGE` |
| `0x0006` | 6 | `TRADE_ACCEPT` | `GAME_SMSG_TRADE_ACCEPT` |
| `0x0007` | 7 | — | — |
| `0x0008` | 8 | `TRADE_OFFERED_COUNT` | `GAME_SMSG_TRADE_OFFERED_COUNT` |
| `0x0009` | 9 | — | — |
| `0x000A` | 10 | — | — |
| `0x000B` | 11 | — | — |
| `0x000C` | 12 | `PING_REQUEST` | `GAME_SMSG_PING_REQUEST` |
| `0x000D` | 13 | `PING_REPLY` | `GAME_SMSG_PING_REPLY` |
| `0x000E` | 14 | `FRIENDLIST_MESSAGE` | `GAME_SMSG_FRIENDLIST_MESSAGE` |
| `0x000F` | 15 | `ACCOUNT_FEATURE` | `GAME_SMSG_ACCOUNT_FEATURE` |
| `0x0010` | 16 | — | — |
| `0x0011` | 17 | — | — |
| `0x0012` | 18 | — | — |
| `0x0013` | 19 | — | — |
| `0x0014` | 20 | — | — |
| `0x0015` | 21 | — | — |
| `0x0016` | 22 | — | — |
| `0x0017` | 23 | — | — |
| `0x0018` | 24 | `PVP_UPDATE_UNLOCKED_HEROES` | `GAME_SMSG_UNLOCKED_PVP_HEROES` |
| `0x0019` | 25 | — | — |
| `0x001A` | 26 | `PVP_ITEM_STREAM_ADD` | `GAME_SMSG_PVP_ITEM_ADD_UNLOCK` |
| `0x001B` | 27 | `PVP_ITEM_STREAM_END` | `GAME_SMSG_PVP_ITEM_END` |
| `0x001C` | 28 | — | — |
| `0x001D` | 29 | `PVP_UPDATE_UNLOCKED_SKILLS` | `GAME_SMSG_UPDATE_PVP_UNLOCKED_SKILLS` |
| `0x001E` | 30 | `WORLD_SIMULATION_TICK` | `GAME_SMSG_WORLD_SIMULATION_TICK` |
| `0x001F` | 31 | `WORLD_UPDATE_LOAD_TIME` | `GAME_SMSG_AGENT_LOAD_TIME` |
| `0x0020` | 32 | `WORLD_CREATE_AGENT` | `GAME_SMSG_CREATE_AGENT` |
| `0x0021` | 33 | `WORLD_REMOVE_AGENT` | `GAME_SMSG_AGENT_REMOVE` |
| `0x0022` | 34 | `WORLD_UPDATE_CONTROLLED_AGENT` | `GAME_SMSG_UPDATE_PLAYER_AGENT` |
| `0x0023` | 35 | — | — |
| `0x0024` | 36 | — | — |
| `0x0025` | 37 | `AGENT_UPDATE_DIRECTION` | `GAME_SMSG_AGENT_UPDATE_DIRECTION` |
| `0x0026` | 38 | — | — |
| `0x0027` | 39 | `AGENT_UPDATE_SPEED_BASE` | `GAME_SMSG_AGENT_UPDATE_SPEED_BASE` |
| `0x0028` | 40 | `AGENT_STOP_MOVING` | `GAME_SMSG_AGENT_STOP_MOVING` |
| `0x0029` | 41 | `AGENT_MOVE_TO_POINT` | `GAME_SMSG_MOVE_AGENT_TO_POINT` |
| `0x002A` | 42 | `AGENT_UPDATE_DESTINATION` | `GAME_SMSG_AGENT_UPDATE_DESTINATION` |
| `0x002B` | 43 | `AGENT_UPDATE_SPEED` | `GAME_SMSG_AGENT_UPDATE_SPEED` |
| `0x002C` | 44 | `AGENT_UPDATE_POSITION` | `GAME_SMSG_AGENT_UPDATE_POSITION` |
| `0x002D` | 45 | `AGENT_PLAYER_DIE` | `GAME_SMSG_AGENT_PLAYER_DIE` |
| `0x002E` | 46 | `AGENT_UPDATE_ROTATION` | `GAME_SMSG_AGENT_UPDATE_ROTATION` |
| `0x002F` | 47 | `AGENT_UPDATE_ALLEGIANCE` | `GAME_SMSG_AGENT_UPDATE_ALLEGIANCE` |
| `0x0030` | 48 | `CHARACTER_UPDATE_INFO` | `GAME_SMSG_PLAYER_HERO_NAME_AND_INFO` |
| `0x0031` | 49 | `CHARACTER_UPDATE_NAME` | `GAME_SMSG_HERO_ACCOUNT_NAME` |
| `0x0032` | 50 | — | — |
| `0x0033` | 51 | `MESSAGE_OF_THE_DAY` | `GAME_SMSG_MESSAGE_OF_THE_DAY` |
| `0x0034` | 52 | `AGENT_PINGED` | `GAME_SMSG_AGENT_PINGED` |
| `0x0035` | 53 | — | — |
| `0x0036` | 54 | — | — |
| `0x0037` | 55 | `AGENT_UPDATE_ATTRIBUTE_POINTS` | `GAME_SMSG_AGENT_UPDATE_ATTRIBUTE_POINTS` |
| `0x0038` | 56 | — | — |
| `0x0039` | 57 | — | — |
| `0x003A` | 58 | `AGENT_UPDATE_ATTRIBUTES` | `GAME_SMSG_AGENT_UPDATE_ATTRIBUTES` |
| `0x003B` | 59 | `AGENT_UPDATE_ATTRIBUTE` | — |
| `0x003C` | 60 | — | — |
| `0x003D` | 61 | — | `GAME_SMSG_AGENT_ALLY_DESTROY` |
| `0x003E` | 62 | `AGENT_ALLY_DESTROY` | `GAME_SMSG_EFFECT_UPKEEP_ADDED` |
| `0x003F` | 63 | `EFFECT_UPKEEP_ADDED` | `GAME_SMSG_EFFECT_UPKEEP_REMOVED` |
| `0x0040` | 64 | `EFFECT_UPKEEP_REMOVED` | `GAME_SMSG_EFFECT_UPKEEP_APPLIED` |
| `0x0041` | 65 | `EFFECT_UPKEEP_APPLIED` | `GAME_SMSG_EFFECT_APPLIED` |
| `0x0042` | 66 | `EFFECT_APPLIED` | `GAME_SMSG_EFFECT_RENEWED` |
| `0x0043` | 67 | `EFFECT_RENEWED` | `GAME_SMSG_EFFECT_REMOVED` |
| `0x0044` | 68 | `EFFECT_REMOVED` | — |
| `0x0045` | 69 | — | `GAME_SMSG_SCREEN_SHAKE` |
| `0x0046` | 70 | `SCREEN_SHAKE` | — |
| `0x0047` | 71 | — | `GAME_SMSG_AGENT_DISPLAY_CAPE` |
| `0x0048` | 72 | `AGENT_DISPLAY_CAPE` | `GAME_SMSG_QUEST_ADD` |
| `0x0049` | 73 | `QUEST_ADD` | — |
| `0x004A` | 74 | — | — |
| `0x004B` | 75 | — | `GAME_SMSG_QUEST_DESCRIPTION` |
| `0x004C` | 76 | `QUEST_DESCRIPTION` | — |
| `0x004D` | 77 | — | — |
| `0x004E` | 78 | — | — |
| `0x0050` | 80 | `QUEST_GENERAL_INFO` | `GAME_SMSG_QUEST_UPDATE_MARKER` |
| `0x0051` | 81 | `QUEST_UPDATE_MARKER` | `GAME_SMSG_QUEST_REMOVE` |
| `0x0052` | 82 | `QUEST_REMOVE` | `GAME_SMSG_QUEST_ADD_MARKER` |
| `0x0053` | 83 | `QUEST_ADD_MARKER` | `GAME_SMSG_QUEST_UPDATE_NAME` |
| `0x0054` | 84 | `QUEST_UPDATE_NAME` | — |
| `0x0056` | 86 | `NPC_UPDATE_PROPERTIES` | `GAME_SMSG_NPC_UPDATE_MODEL` |
| `0x0057` | 87 | `NPC_UPDATE_MODEL` | — |
| `0x0058` | 88 | — | `GAME_SMSG_UPDATE_PLAYER_INFO` |
| `0x0059` | 89 | `PLAYER_UPDATE_AGENT_INFO` | `GAME_SMSG_AGENT_DESTROY_PLAYER` |
| `0x005A` | 90 | `AGENT_DESTROY_PLAYER` | — |
| `0x005B` | 91 | — | — |
| `0x005C` | 92 | — | `GAME_SMSG_CHAT_MESSAGE_CORE` |
| `0x005D` | 93 | `CHAT_MESSAGE_CORE` | `GAME_SMSG_CHAT_MESSAGE_SERVER` |
| `0x005E` | 94 | `CHAT_MESSAGE_SERVER` | `GAME_SMSG_CHAT_MESSAGE_NPC` |
| `0x005F` | 95 | `CHAT_MESSAGE_NPC` | `GAME_SMSG_CHAT_MESSAGE_GLOBAL` |
| `0x0060` | 96 | `CHAT_MESSAGE_GLOBAL` | `GAME_SMSG_CHAT_MESSAGE_LOCAL` |
| `0x0061` | 97 | `CHAT_MESSAGE_LOCAL` | `GAME_SMSG_HERO_BEHAVIOR` |
| `0x0062` | 98 | `HERO_BEHAVIOR` | — |
| `0x0063` | 99 | — | `GAME_SMSG_HERO_SKILL_STATUS` |
| `0x0064` | 100 | `HERO_SKILL_STATUS` | `GAME_SMSG_HERO_SKILL_STATUS_BITMAP` |
| `0x0065` | 101 | `HERO_SKILL_STATUS_BITMAP` | — |
| `0x0066` | 102 | — | — |
| `0x0067` | 103 | — | — |
| `0x0068` | 104 | — | — |
| `0x0069` | 105 | — | — |
| `0x006A` | 106 | — | `GAME_SMSG_POST_PROCESS` |
| `0x006B` | 107 | `POST_PROCESS` | `GAME_SMSG_DUNGEON_REWARD` |
| `0x006C` | 108 | `DUNGEON_REWARD` | `GAME_SMSG_NPC_UPDATE_WEAPONS` |
| `0x006D` | 109 | `NPC_UPDATE_WEAPONS` | `GAME_SMSG_UPDATE_AGENT_VISUAL_EQUIPMENT` |
| `0x006E` | 110 | `UPDATE_AGENT_VISUAL_EQUIPMENT` | — |
| `0x006F` | 111 | — | `GAME_SMSG_HARD_MODE_UNLOCKED` |
| `0x0070` | 112 | `HARD_MODE_UNLOCKED` | — |
| `0x0071` | 113 | — | — |
| `0x0072` | 114 | — | — |
| `0x0073` | 115 | — | `GAME_SMSG_MERCENARY_INFO` |
| `0x0074` | 116 | `MERCENARY_INFO` | — |
| `0x0075` | 117 | — | — |
| `0x0076` | 118 | — | — |
| `0x0077` | 119 | — | — |
| `0x0078` | 120 | — | — |
| `0x0079` | 121 | — | — |
| `0x007A` | 122 | — | — |
| `0x007B` | 123 | — | — |
| `0x007C` | 124 | — | — |
| `0x007D` | 125 | — | `GAME_SMSG_DIALOG_BUTTON` |
| `0x007E` | 126 | `DIALOG_BUTTON` | — |
| `0x0080` | 128 | `DIALOG_BODY` | `GAME_SMSG_DIALOG_SENDER` |
| `0x0081` | 129 | `DIALOG_SENDER` | — |
| `0x0082` | 130 | — | `GAME_SMSG_WINDOW_OPEN` |
| `0x0083` | 131 | `WINDOW_OPEN` | `GAME_SMSG_WINDOW_ADD_ITEMS` |
| `0x0084` | 132 | `WINDOW_ADD_ITEMS` | `GAME_SMSG_WINDOW_ITEMS_END` |
| `0x0085` | 133 | `WINDOW_ITEMS_END` | `GAME_SMSG_WINDOW_ITEM_STREAM_END` |
| `0x0086` | 134 | `WINDOW_ITEM_STREAM_END` | — |
| `0x0087` | 135 | — | — |
| `0x0088` | 136 | — | — |
| `0x0089` | 137 | — | `GAME_SMSG_CARTOGRAPHY_DATA` |
| `0x008A` | 138 | `CARTOGRAPHY_DATA` | — |
| `0x008B` | 139 | — | — |
| `0x008C` | 140 | — | — |
| `0x008D` | 141 | — | — |
| `0x008E` | 142 | — | — |
| `0x008F` | 143 | — | — |
| `0x0090` | 144 | — | `GAME_SMSG_COMPASS_DRAWING` |
| `0x0091` | 145 | `COMPASS_DRAWING` | — |
| `0x0092` | 146 | — | — |
| `0x0093` | 147 | — | `GAME_SMSG_UNLOCKED_MAPS` |
| `0x0094` | 148 | `MAP_UPDATE_UNLOCKED_LIST` | — |
| `0x0095` | 149 | — | — |
| `0x0096` | 150 | — | — |
| `0x0097` | 151 | — | — |
| `0x0098` | 152 | — | `GAME_SMSG_UPDATE_CURRENT_MAP` |
| `0x0099` | 153 | `MAP_UPDATE_CURRENT` | `GAME_SMSG_AGENT_UPDATE_SCALE` |
| `0x009A` | 154 | `AGENT_UPDATE_SCALE` | `GAME_SMSG_AGENT_UPDATE_NPC_NAME` |
| `0x009B` | 155 | `AGENT_UPDATE_NPC_NAME` | — |
| `0x009C` | 156 | — | — |
| `0x009D` | 157 | — | `GAME_SMSG_AGENT_DISPLAY_DIALOG` |
| `0x009E` | 158 | `AGENT_DISPLAY_DIALOG` | `GAME_SMSG_UPDATE_AGENT_INT_PROPERTY` |
| `0x009F` | 159 | `AGENT_PROPERTY_UPDATE_INT` | `GAME_SMSG_UPDATE_AGENT_INT_PROPERTY_TARGET` |
| `0x00A0` | 160 | `AGENT_PROPERTY_UPDATE_INT_TARGET` | `GAME_SMSG_AGENT_ATTR_PLAY_EFFECT` |
| `0x00A1` | 161 | `AGENT_PROPERTY_PLAY_EFFECT` | `GAME_SMSG_UPDATE_AGENT_FLOAT_PROPERTY` |
| `0x00A2` | 162 | `AGENT_PROPERTY_UPDATE_FLOAT` | `GAME_SMSG_UPDATE_AGENT_FLOAT_PROPERTY_TARGET` |
| `0x00A3` | 163 | `AGENT_PROPERTY_UPDATE_FLOAT_TARGET` | `GAME_SMSG_AGENT_PROJECTILE_LAUNCHED` |
| `0x00A4` | 164 | `AGENT_PROJECTILE_LAUNCHED` | `GAME_SMSG_SPEECH_BUBBLE` |
| `0x00A5` | 165 | `AGENT_UPDATE_SPEECH_BUBBLE` | `GAME_SMSG_AGENT_UPDATE_PROFESSION` |
| `0x00A6` | 166 | `AGENT_UPDATE_PROFESSION` | — |
| `0x00A7` | 167 | — | — |
| `0x00A8` | 168 | — | — |
| `0x00A9` | 169 | — | `GAME_SMSG_AGENT_CREATE_NPC` |
| `0x00AA` | 170 | `AGENT_CREATE_NPC` | — |
| `0x00AB` | 171 | — | — |
| `0x00AC` | 172 | `AGENT_UPDATE_OBSERVED_TARGET` | — |
| `0x00AD` | 173 | — | `GAME_SMSG_UPDATE_AGENT_MODEL` |
| `0x00AE` | 174 | `AGENT_UPDATE_MODEL` | — |
| `0x00AF` | 175 | — | `GAME_SMSG_UPDATE_AGENT_PARTYSIZE` |
| `0x00B0` | 176 | `PLAYER_UPDATE_PARTY_SIZE` | — |
| `0x00B1` | 177 | `PLAYER_UPDATE_PARTY` | — |
| `0x00B2` | 178 | — | — |
| `0x00B3` | 179 | — | — |
| `0x00B4` | 180 | — | — |
| `0x00B5` | 181 | — | `GAME_SMSG_PLAYER_UNLOCKED_PROFESSION` |
| `0x00B6` | 182 | `PLAYER_UPDATE_UNLOCKED_PROFESSIONS` | `GAME_SMSG_PLAYER_UPDATE_PROFESSION` |
| `0x00B7` | 183 | `PLAYER_UPDATE_PROFESSION` | — |
| `0x00B8` | 184 | — | `GAME_SMSG_MISSION_INFOBOX_ADD` |
| `0x00B9` | 185 | `MISSION_INFOBOX_ADD` | `GAME_SMSG_MISSION_STREAM_START` |
| `0x00BA` | 186 | `MISSION_STREAM_START` | `GAME_SMSG_MISSION_OBJECTIVE_ADD` |
| `0x00BB` | 187 | `MISSION_OBJECTIVE_ADD` | `GAME_SMSG_MISSION_OBJECTIVE_COMPLETE` |
| `0x00BC` | 188 | `MISSION_OBJECTIVE_COMPLETE` | `GAME_SMSG_MISSION_OBJECTIVE_UPDATE_STRING` |
| `0x00BD` | 189 | `MISSION_OBJECTIVE_UPDATE_STRING` | — |
| `0x00BE` | 190 | — | — |
| `0x00BF` | 191 | — | — |
| `0x00C0` | 192 | — | — |
| `0x00C1` | 193 | — | — |
| `0x00C2` | 194 | — | `GAME_SMSG_WINDOW_MERCHANT` |
| `0x00C3` | 195 | `MERCHANT_WINDOW_OPEN` | `GAME_SMSG_WINDOW_OWNER` |
| `0x00C4` | 196 | `MERCHANT_WINDOW_UPDATE_OWNER` | — |
| `0x00C5` | 197 | — | `GAME_SMSG_TRANSACTION_REJECT` |
| `0x00C6` | 198 | `TRADER_TRANSACTION_REJECT` | — |
| `0x00C7` | 199 | — | — |
| `0x00C8` | 200 | — | — |
| `0x00C9` | 201 | — | — |
| `0x00CA` | 202 | — | — |
| `0x00CB` | 203 | — | `GAME_SMSG_TRANSACTION_DONE` |
| `0x00CC` | 204 | `TRADER_TRANSACTION_DONE` | — |
| `0x00CD` | 205 | `TRADER_WINDOW_OPEN` | — |
| `0x00CE` | 206 | — | — |
| `0x00CF` | 207 | — | — |
| `0x00D0` | 208 | — | — |
| `0x00D1` | 209 | — | — |
| `0x00D2` | 210 | — | — |
| `0x00D3` | 211 | — | — |
| `0x00D4` | 212 | — | — |
| `0x00D5` | 213 | — | — |
| `0x00D6` | 214 | — | — |
| `0x00D7` | 215 | — | — |
| `0x00D8` | 216 | — | `GAME_SMSG_SKILLBAR_UPDATE_SKILL` |
| `0x00D9` | 217 | `SKILLBAR_UPDATE_SKILL` | `GAME_SMSG_SKILLBAR_UPDATE` |
| `0x00DA` | 218 | `SKILLBAR_UPDATE` | `GAME_SMSG_UPDATE_PVE_UNLOCKED_SKILLS` |
| `0x00DB` | 219 | `UPDATE_UNLOCKED_SKILLS` | `GAME_SMSG_SKILL_ADD_TO_WINDOW_COUNT` |
| `0x00DC` | 220 | `SKILL_WINDOW_COUNT` | — |
| `0x00DD` | 221 | `SKILL_WINDOW_COUNT_2` | — |
| `0x00DE` | 222 | — | — |
| `0x00DF` | 223 | — | `GAME_SMSG_SKILL_ADD_TO_WINDOWS_DATA` |
| `0x00E0` | 224 | `SKILL_WINDOW_DATA` | `GAME_SMSG_SKILL_ADD_TO_WINDOWS_END` |
| `0x00E1` | 225 | `SKILL_WINDOW_END` | `GAME_SMSG_SKILL_INTERUPTED` |
| `0x00E2` | 226 | `SKILL_INTERRUPTED` | `GAME_SMSG_SKILL_CANCEL` / `GAME_SMSG_SKILL_ACTIVATED` |
| `0x00E3` | 227 | `SKILL_ACTIVATED` | `GAME_SMSG_SKILL_ACTIVATE` |
| `0x00E4` | 228 | `SKILL_ACTIVATE` | `GAME_SMSG_SKILL_RECHARGE` |
| `0x00E5` | 229 | `SKILL_RECHARGE` | `GAME_SMSG_SKILL_RECHARGED` |
| `0x00E6` | 230 | `SKILL_RECHARGED` | — |
| `0x00E7` | 231 | — | — |
| `0x00E8` | 232 | — | `GAME_SMSG_PLAYER_UPDATE_FACTIONS` |
| `0x00E9` | 233 | `CHARACTER_UPDATE_FACTIONS` | `GAME_SMSG_PLAYER_FACTION_MAX_KURZICK` |
| `0x00EA` | 234 | `CHARACTER_FACTION_MAX_KURZICK` | `GAME_SMSG_PLAYER_FACTION_MAX_LUXON` |
| `0x00EB` | 235 | `CHARACTER_FACTION_MAX_LUXON` | `GAME_SMSG_PLAYER_FACTION_MAX_BALTHAZAR` |
| `0x00EC` | 236 | `CHARACTER_FACTION_MAX_BALTHAZAR` | `GAME_SMSG_PLAYER_FACTION_MAX_IMPERIAL` |
| `0x00ED` | 237 | `CHARACTER_FACTION_MAX_IMPERIAL` | `GAME_SMSG_PLAYER_FACTION_UPDATE` |
| `0x00EE` | 238 | `CHARACTER_FACTION_UPDATE` | — |
| `0x00EF` | 239 | — | `GAME_SMSG_AGENT_INITIAL_EFFECTS` |
| `0x00F0` | 240 | `AGENT_INITIAL_EFFECTS` | `GAME_SMSG_AGENT_UPDATE_EFFECTS` |
| `0x00F1` | 241 | `AGENT_UPDATE_EFFECTS` | `GAME_SMSG_INSTANCE_LOADED` |
| `0x00F2` | 242 | `INSTANCE_LOADED` | `GAME_SMSG_TITLE_RANK_DATA` |
| `0x00F3` | 243 | `TITLE_RANK_DATA` | `GAME_SMSG_TITLE_RANK_DISPLAY` |
| `0x00F4` | 244 | `TITLE_RANK_DISPLAY` | `GAME_SMSG_TITLE_UPDATE` |
| `0x00F5` | 245 | `TITLE_UPDATE` | `GAME_SMSG_TITLE_TRACK_INFO` |
| `0x00F6` | 246 | `TITLE_TRACK_INFO` | `GAME_SMSG_ITEM_PRICE_QUOTE` |
| `0x00F7` | 247 | `ITEM_PRICE_QUOTE` | — |
| `0x00F8` | 248 | — | `GAME_SMSG_ITEM_PRICES` |
| `0x00F9` | 249 | `ITEM_PRICES` | `GAME_SMSG_VANQUISH_PROGRESS` |
| `0x00FA` | 250 | `VANQUISH_PROGRESS` | `GAME_SMSG_VANQUISH_COMPLETE` |
| `0x00FB` | 251 | `VANQUISH_COMPLETE` | — |
| `0x00FC` | 252 | — | — |
| `0x00FD` | 253 | — | `GAME_SMSG_CINEMATIC_SKIP_EVERYONE` |
| `0x00FE` | 254 | `CINEMATIC_SKIP_EVERYONE` | `GAME_SMSG_CINEMATIC_SKIP_COUNT` |
| `0x00FF` | 255 | `CINEMATIC_SKIP_COUNT` | `GAME_SMSG_CINEMATIC_START` |
| `0x0100` | 256 | `CINEMATIC_START` | — |
| `0x0101` | 257 | — | `GAME_SMSG_CINEMATIC_TEXT` |
| `0x0102` | 258 | `CINEMATIC_TEXT` | `GAME_SMSG_CINEMATIC_DATA_END` |
| `0x0103` | 259 | `CINEMATIC_DATA_END` | `GAME_SMSG_CINEMATIC_DATA` |
| `0x0104` | 260 | `CINEMATIC_DATA` | `GAME_SMSG_CINEMATIC_END` |
| `0x0105` | 261 | `CINEMATIC_END` | — |
| `0x0106` | 262 | — | — |
| `0x0107` | 263 | — | — |
| `0x0108` | 264 | — | — |
| `0x0109` | 265 | — | `GAME_SMSG_SIGNPOST_BUTTON` |
| `0x010A` | 266 | `SIGNPOST_BUTTON` | `GAME_SMSG_SIGNPOST_BODY` |
| `0x010B` | 267 | `SIGNPOST_BODY` | `GAME_SMSG_SIGNPOST_SENDER` |
| `0x010C` | 268 | `SIGNPOST_SENDER` | — |
| `0x010D` | 269 | — | `GAME_SMSG_MANIPULATE_MAP_OBJECT` |
| `0x010E` | 270 | `MANIPULATE_MAP_OBJECT` | — |
| `0x010F` | 271 | — | — |
| `0x0110` | 272 | — | `GAME_SMSG_MANIPULATE_MAP_OBJECT2` |
| `0x0111` | 273 | `MANIPULATE_MAP_OBJECT2` | — |
| `0x0112` | 274 | — | — |
| `0x0113` | 275 | — | — |
| `0x0114` | 276 | — | — |
| `0x0115` | 277 | — | — |
| `0x0116` | 278 | — | — |
| `0x0117` | 279 | — | `GAME_SMSG_GUILD_PLAYER_ROLE` |
| `0x0118` | 280 | `GUILD_PLAYER_ROLE` | — |
| `0x0119` | 281 | — | `GAME_SMSG_TOWN_ALLIANCE_OBJECT` |
| `0x011A` | 282 | `TOWN_ALLIANCE_OBJECT` | — |
| `0x011B` | 283 | — | — |
| `0x011C` | 284 | `GUILD_CONTROL_011C` | — |
| `0x011D` | 285 | — | — |
| `0x011E` | 286 | — | — |
| `0x011F` | 287 | — | `GAME_SMSG_GUILD_ALLIANCE_INFO` |
| `0x0120` | 288 | `GUILD_ALLIANCE_INFO` | `GAME_SMSG_GUILD_GENERAL_INFO` |
| `0x0121` | 289 | `GUILD_GENERAL_INFO` | `GAME_SMSG_GUILD_CHANGE_FACTION` |
| `0x0122` | 290 | `GUILD_CHANGE_FACTION` | `GAME_SMSG_GUILD_INVITE_RECEIVED` |
| `0x0123` | 291 | `GUILD_INVITE_RECEIVED` | — |
| `0x0124` | 292 | — | — |
| `0x0125` | 293 | — | — |
| `0x0126` | 294 | — | `GAME_SMSG_GUILD_PLAYER_INFO` |
| `0x0127` | 295 | `GUILD_PLAYER_INFO` | `GAME_SMSG_GUILD_PLAYER_REMOVE` |
| `0x0128` | 296 | `GUILD_PLAYER_REMOVE` | — |
| `0x0129` | 297 | — | `GAME_SMSG_GUILD_PLAYER_CHANGE_COMPLETE` |
| `0x012A` | 298 | `GUILD_PLAYER_CHANGE_COMPLETE` | `GAME_SMSG_GUILD_CHANGE_PLAYER_CONTEXT` |
| `0x012B` | 299 | `GUILD_CHANGE_PLAYER_CONTEXT` | `GAME_SMSG_GUILD_CHANGE_PLAYER_STATUS` |
| `0x012C` | 300 | `GUILD_CHANGE_PLAYER_STATUS` | `GAME_SMSG_GUILD_CHANGE_PLAYER_TYPE` |
| `0x012D` | 301 | `GUILD_CHANGE_PLAYER_TYPE` | — |
| `0x012E` | 302 | `GUILD_CONTROL_012E` | — |
| `0x012F` | 303 | — | — |
| `0x0130` | 304 | — | — |
| `0x0131` | 305 | — | — |
| `0x0132` | 306 | — | — |
| `0x0133` | 307 | — | — |
| `0x0134` | 308 | — | `GAME_SMSG_ITEM_UPDATE_OWNER` |
| `0x0135` | 309 | `ITEM_UPDATE_OWNER` | — |
| `0x0136` | 310 | — | — |
| `0x0137` | 311 | — | — |
| `0x0138` | 312 | — | `GAME_SMSG_ITEM_UPDATE_QUANTITY` |
| `0x0139` | 313 | `ITEM_UPDATE_QUANTITY` | `GAME_SMSG_ITEM_UPDATE_CUSTOMIZED_NAME` |
| `0x013A` | 314 | `ITEM_UPDATE_CUSTOMIZED_NAME` | — |
| `0x013B` | 315 | — | — |
| `0x013C` | 316 | — | — |
| `0x013D` | 317 | — | `GAME_SMSG_ITEM_MOVED_TO_LOCATION` |
| `0x013E` | 318 | `ITEM_MOVED_TO_LOCATION` | `GAME_SMSG_INVENTORY_CREATE_BAG` |
| `0x013F` | 319 | `INVENTORY_CREATE_BAG` | `GAME_SMSG_UPDATE_GOLD_CHARACTER` |
| `0x0140` | 320 | `UPDATE_GOLD_CHARACTER` | `GAME_SMSG_UPDATE_GOLD_STORAGE` |
| `0x0141` | 321 | `UPDATE_GOLD_STORAGE` | — |
| `0x0142` | 322 | — | — |
| `0x0143` | 323 | — | `GAME_SMSG_ITEM_STREAM_CREATE` |
| `0x0144` | 324 | `ITEM_STREAM_CREATE` | `GAME_SMSG_ITEM_STREAM_DESTROY` |
| `0x0145` | 325 | `ITEM_STREAM_DESTROY` | — |
| `0x0146` | 326 | — | `GAME_SMSG_ITEM_WEAPON_SET` |
| `0x0147` | 327 | `ITEM_WEAPON_SET` | `GAME_SMSG_ITEM_SET_ACTIVE_WEAPON_SET` |
| `0x0148` | 328 | `ITEM_SET_ACTIVE_WEAPON_SET` | — |
| `0x0149` | 329 | — | — |
| `0x014B` | 331 | `ITEM_CHANGE_LOCATION` | — |
| `0x014C` | 332 | — | `GAME_SMSG_ITEM_REMOVE` |
| `0x014D` | 333 | `ITEM_REMOVE` | — |
| `0x014E` | 334 | — | `GAME_SMSG_GOLD_CHARACTER_REMOVE` |
| `0x014F` | 335 | `GOLD_CHARACTER_REMOVE` | `GAME_SMSG_GOLD_STORAGE_REMOVE` |
| `0x0150` | 336 | `GOLD_STORAGE_REMOVE` | — |
| `0x0151` | 337 | — | — |
| `0x0152` | 338 | — | — |
| `0x0153` | 339 | — | `GAME_SMSG_TOME_SHOW_SKILLS` |
| `0x0154` | 340 | `TOME_SHOW_SKILLS` | — |
| `0x0155` | 341 | — | — |
| `0x0156` | 342 | — | — |
| `0x0157` | 343 | — | — |
| `0x0158` | 344 | — | — |
| `0x0159` | 345 | — | `GAME_SMSG_ITEM_SET_PROFESSION` |
| `0x015A` | 346 | `ITEM_SET_PROFESSION` | — |
| `0x015B` | 347 | — | — |
| `0x015C` | 348 | — | — |
| `0x015D` | 349 | — | `GAME_SMSG_CREATE_UNNAMED_ITEM` |
| `0x015E` | 350 | — | — |
| `0x015F` | 351 | `CREATE_UNNAMED_ITEM` | — |
| `0x0160` | 352 | — | `GAME_SMSG_CREATE_NAMED_ITEM` |
| `0x0161` | 353 | `CREATE_NAMED_ITEM` | `GAME_SMSG_ITEM_REUSE_ID` |
| `0x0162` | 354 | `ITEM_REUSE_ID` | `GAME_SMSG_ITEM_SALVAGE_SESSION_START` |
| `0x0163` | 355 | `ITEM_SALVAGE_SESSION_START` | `GAME_SMSG_ITEM_SALVAGE_SESSION_CANCEL` |
| `0x0164` | 356 | `ITEM_SALVAGE_SESSION_CANCEL` | `GAME_SMSG_ITEM_SALVAGE_SESSION_DONE` |
| `0x0165` | 357 | `ITEM_SALVAGE_SESSION_DONE` | `GAME_SMSG_ITEM_SALVAGE_SESSION_SUCCESS` |
| `0x0166` | 358 | `ITEM_SALVAGE_SESSION_SUCCESS` | `GAME_SMSG_ITEM_SALVAGE_SESSION_ITEM_KEPT` |
| `0x0167` | 359 | `ITEM_SALVAGE_SESSION_ITEM_KEPT` | — |
| `0x0168` | 360 | — | — |
| `0x0169` | 361 | — | — |
| `0x016A` | 362 | — | — |
| `0x016B` | 363 | — | — |
| `0x016C` | 364 | — | — |
| `0x016D` | 365 | — | — |
| `0x016E` | 366 | `ACCOUNT_UNLOCK_STREAM_FINALIZE` | — |
| `0x016F` | 367 | `ACCOUNT_UNLOCK_HERO_BEGIN` | — |
| `0x0170` | 368 | `ACCOUNT_UNLOCK_HERO_END` | — |
| `0x0171` | 369 | `ACCOUNT_UNLOCKED_HERO` | — |
| `0x0172` | 370 | — | — |
| `0x0173` | 371 | — | — |
| `0x0174` | 372 | — | — |
| `0x0175` | 373 | — | — |
| `0x0176` | 374 | — | — |
| `0x0177` | 375 | — | — |
| `0x0178` | 376 | — | — |
| `0x0179` | 377 | — | — |
| `0x017A` | 378 | — | `GAME_SMSG_INSTANCE_SHOW_WIN` |
| `0x017B` | 379 | `INSTANCE_SHOW_WIN` | `GAME_SMSG_INSTANCE_LOAD_HEAD` |
| `0x017C` | 380 | `INSTANCE_LOAD_HEAD` | `GAME_SMSG_INSTANCE_LOAD_PLAYER_NAME` |
| `0x017D` | 381 | `INSTANCE_LOAD_PLAYER_NAME` | `GAME_SMSG_INSTANCE_COUNTDOWN_STOP` |
| `0x017E` | 382 | `INSTANCE_COUNTDOWN_STOP` | — |
| `0x017F` | 383 | — | `GAME_SMSG_INSTANCE_COUNTDOWN` |
| `0x0180` | 384 | `INSTANCE_COUNTDOWN` | — |
| `0x0181` | 385 | — | — |
| `0x0182` | 386 | — | — |
| `0x0183` | 387 | — | — |
| `0x0184` | 388 | — | — |
| `0x0185` | 389 | — | `GAME_SMSG_INSTANCE_PLAYER_DATA_START` |
| `0x0186` | 390 | `INSTANCE_PLAYER_DATA_START` | — |
| `0x0187` | 391 | — | `GAME_SMSG_CHAR_CREATION_SUCCESS` |
| `0x0188` | 392 | `CHAR_CREATION_SUCCESS` | `GAME_SMSG_CHAR_CREATION_START` |
| `0x0189` | 393 | `CHAR_CREATION_START` | `GAME_SMSG_INSTANCE_PLAYER_DATA_DONE` |
| `0x018A` | 394 | `INSTANCE_PLAYER_DATA_DONE` | `GAME_SMSG_CHAR_CREATION_ERROR` |
| `0x018B` | 395 | `CHAR_CREATION_ERROR` | — |
| `0x018C` | 396 | — | — |
| `0x018D` | 397 | — | `GAME_SMSG_INSTANCE_LOAD_FINISH` |
| `0x018E` | 398 | `INSTANCE_LOAD_FINISH` | — |
| `0x018F` | 399 | — | `GAME_SMSG_JUMBO_MESSAGE` |
| `0x0190` | 400 | `JUMBO_MESSAGE` | — |
| `0x0191` | 401 | `INSTANCE_REDIRECT` | — |
| `0x0192` | 402 | — | — |
| `0x0193` | 403 | — | — |
| `0x0194` | 404 | — | `GAME_SMSG_INSTANCE_LOAD_SPAWN_POINT` |
| `0x0195` | 405 | `INSTANCE_LOAD_SPAWN_POINT` | `GAME_SMSG_INSTANCE_MANIFEST_DATA` |
| `0x0196` | 406 | `INSTANCE_MANIFEST_DATA` | `GAME_SMSG_INSTANCE_MANIFEST_DONE` |
| `0x0197` | 407 | `INSTANCE_MANIFEST_DONE` | `GAME_SMSG_INSTANCE_MANIFEST_PHASE` |
| `0x0198` | 408 | `INSTANCE_MANIFEST_PHASE` | `GAME_SMSG_INSTANCE_LOAD_INFO` |
| `0x0199` | 409 | `INSTANCE_LOAD_INFO` | — |
| `0x019A` | 410 | — | — |
| `0x019B` | 411 | — | — |
| `0x019C` | 412 | — | — |
| `0x019D` | 413 | — | — |
| `0x019E` | 414 | — | — |
| `0x019F` | 415 | — | `GAME_SMSG_CREATE_MISSION_PROGRESS` |
| `0x01A0` | 416 | `CREATE_MISSION_PROGRESS` | — |
| `0x01A1` | 417 | — | `GAME_SMSG_UPDATE_MISSION_PROGRESS` |
| `0x01A2` | 418 | `UPDATE_MISSION_PROGRESS` | — |
| `0x01A3` | 419 | — | — |
| `0x01A4` | 420 | — | `GAME_SMSG_TRANSFER_GAME_SERVER_INFO` |
| `0x01A5` | 421 | `TRANSFER_GAME_SERVER_INFO` | — |
| `0x01A6` | 422 | — | — |
| `0x01A7` | 423 | — | — |
| `0x01A8` | 424 | — | — |
| `0x01A9` | 425 | — | — |
| `0x01AA` | 426 | — | `GAME_SMSG_READY_FOR_MAP_SPAWN` |
| `0x01AB` | 427 | `READY_FOR_MAP_SPAWN` | — |
| `0x01AC` | 428 | — | — |
| `0x01AD` | 429 | — | — |
| `0x01AE` | 430 | — | `GAME_SMSG_DOA_COMPLETE_ZONE` |
| `0x01AF` | 431 | `DOA_COMPLETE_ZONE` | — |
| `0x01B0` | 432 | — | — |
| `0x01B1` | 433 | — | — |
| `0x01B2` | 434 | `CHARACTER_UPDATE_PARTY` | — |
| `0x01B3` | 435 | — | — |
| `0x01B4` | 436 | — | — |
| `0x01B5` | 437 | — | — |
| `0x01B6` | 438 | — | — |
| `0x01B7` | 439 | — | — |
| `0x01B8` | 440 | — | — |
| `0x01B9` | 441 | — | — |
| `0x01BA` | 442 | — | `GAME_SMSG_INSTANCE_TRAVEL_TIMER` |
| `0x01BB` | 443 | `INSTANCE_TRAVEL_TIMER` | `GAME_SMSG_INSTANCE_CANT_ENTER` |
| `0x01BC` | 444 | `INSTANCE_TRAVEL_FAILURE` | — |
| `0x01BD` | 445 | — | `GAME_SMSG_PARTY_SET_DIFFICULTY` |
| `0x01BE` | 446 | `PARTY_SET_DIFFICULTY` | `GAME_SMSG_PARTY_HENCHMAN_ADD` |
| `0x01BF` | 447 | `PARTY_HENCHMAN_ADD` | `GAME_SMSG_PARTY_HENCHMAN_REMOVE` |
| `0x01C0` | 448 | `PARTY_HENCHMAN_REMOVE` | — |
| `0x01C1` | 449 | — | `GAME_SMSG_PARTY_HERO_ADD` |
| `0x01C2` | 450 | `PARTY_HERO_ADD` | `GAME_SMSG_PARTY_HERO_REMOVE` |
| `0x01C3` | 451 | `PARTY_HERO_REMOVE` | `GAME_SMSG_PARTY_INVITE_ADD` |
| `0x01C4` | 452 | `PARTY_INVITE_ADD` | `GAME_SMSG_PARTY_JOIN_REQUEST` |
| `0x01C5` | 453 | `PARTY_JOIN_REQUEST` | `GAME_SMSG_PARTY_INVITE_CANCEL` |
| `0x01C6` | 454 | `PARTY_INVITE_CANCEL` | `GAME_SMSG_PARTY_REQUEST_CANCEL` |
| `0x01C7` | 455 | `PARTY_REQUEST_CANCEL` | `GAME_SMSG_PARTY_REQUEST_RESPONSE` |
| `0x01C8` | 456 | `PARTY_REQUEST_RESPONSE` | `GAME_SMSG_PARTY_INVITE_RESPONSE` |
| `0x01C9` | 457 | `PARTY_INVITE_RESPONSE` | `GAME_SMSG_PARTY_YOU_ARE_LEADER` |
| `0x01CA` | 458 | `PARTY_YOU_ARE_LEADER` | `GAME_SMSG_PARTY_PLAYER_ADD` |
| `0x01CB` | 459 | `PARTY_PLAYER_ADD` | — |
| `0x01CC` | 460 | — | — |
| `0x01CD` | 461 | — | — |
| `0x01CE` | 462 | — | — |
| `0x01CF` | 463 | — | `GAME_SMSG_PARTY_PLAYER_REMOVE` |
| `0x01D0` | 464 | `PARTY_PLAYER_REMOVE` | `GAME_SMSG_PARTY_PLAYER_READY` |
| `0x01D1` | 465 | `PARTY_PLAYER_READY` | `GAME_SMSG_PARTY_CREATE` |
| `0x01D2` | 466 | `PARTY_CREATE` | `GAME_SMSG_PARTY_MEMBER_STREAM_END` |
| `0x01D3` | 467 | `PARTY_MEMBER_STREAM_END` | — |
| `0x01D4` | 468 | — | — |
| `0x01D5` | 469 | — | — |
| `0x01D6` | 470 | — | — |
| `0x01D7` | 471 | — | `GAME_SMSG_PARTY_DEFEATED` |
| `0x01D8` | 472 | `PARTY_DEFEATED` | `GAME_SMSG_PARTY_LOCK` |
| `0x01D9` | 473 | `PARTY_LOCK` | — |
| `0x01DA` | 474 | — | `GAME_SMSG_PARTY_SEARCH_REQUEST_JOIN` |
| `0x01DC` | 476 | `PARTY_SEARCH_REQUEST_DONE` | `GAME_SMSG_PARTY_SEARCH_ADVERTISEMENT` |
| `0x01DD` | 477 | `PARTY_SEARCH_ADVERTISEMENT` | `GAME_SMSG_PARTY_SEARCH_SEEK` |
| `0x01DE` | 478 | `PARTY_SEARCH_SEEK` | `GAME_SMSG_PARTY_SEARCH_REMOVE` |
| `0x01DF` | 479 | `PARTY_SEARCH_REMOVE` | `GAME_SMSG_PARTY_SEARCH_SIZE` |
| `0x01E0` | 480 | `PARTY_SEARCH_SIZE` | `GAME_SMSG_PARTY_SEARCH_TYPE` |
| `0x01E1` | 481 | `PARTY_SEARCH_TYPE` | — |
| `0x01E2` | 482 | — | — |
| `0x01E3` | 483 | — | — |
| `0x01E4` | 484 | — | — |
| `0x01E5` | 485 | — | — |
| `0x01E6` | 486 | — | — |
| `0x01E7` | 487 | — | — |
