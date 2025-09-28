"""
Построитель инструкций для pump.fun платформы.
Адаптированный из src/platforms/pumpfun/instruction_builder.py
"""

import logging
from math import log
from typing import List, Optional
from solders.pubkey import Pubkey
from solders.instruction import Instruction, AccountMeta
from solders.system_program import ID as SYSTEM_PROGRAM_ID
from spl.token.constants import TOKEN_PROGRAM_ID, ASSOCIATED_TOKEN_PROGRAM_ID
from spl.token.instructions import create_associated_token_account
from .address_provider import AddressProvider

try:
    from ..core.pubkeys import (
        PUMP_PROGRAM_ID, PUMP_GLOBAL, PUMP_FEE_RECIPIENT, 
        PUMP_EVENT_AUTHORITY
    )
    from ..core.token_info import TokenInfo
    from .address_provider import AddressProvider
except ImportError:
    try:
        from core.pubkeys import (
            PUMP_PROGRAM_ID, PUMP_GLOBAL, PUMP_FEE_RECIPIENT, 
            PUMP_EVENT_AUTHORITY
        )
        from core.token_info import TokenInfo
        from address_provider import AddressProvider
    except ImportError:
        # Fallback для прямого запуска
        import sys
        import os
        current_dir = os.path.dirname(__file__)
        parent_dir = os.path.dirname(current_dir)
        sys.path.insert(0, parent_dir)
        
        from core.pubkeys import (
            PUMP_PROGRAM_ID, PUMP_GLOBAL, PUMP_FEE_RECIPIENT, 
            PUMP_EVENT_AUTHORITY
        )
        from core.token_info import TokenInfo
        
        # Импортируем AddressProvider напрямую
        import importlib.util
        spec = importlib.util.spec_from_file_location("address_provider", os.path.join(current_dir, "address_provider.py"))
        address_provider_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(address_provider_module)
        AddressProvider = address_provider_module.AddressProvider

logger = logging.getLogger(__name__)

# Discriminators для pump.fun инструкций (из IDL)
BUY_DISCRIMINATOR = bytes([102, 6, 61, 18, 1, 218, 235, 234])
SELL_DISCRIMINATOR = bytes([51, 230, 133, 164, 1, 127, 131, 173])


class InstructionBuilder:
    """
    Построитель инструкций для pump.fun операций - адаптированный из src/
    """

    def __init__(self, address_provider: Optional[AddressProvider] = None):
        self.address_provider = AddressProvider() # address_provider or AddressProvider()
        logger.info("InstructionBuilder инициализирован (новая версия)")

    def build_buy_instruction(
        self,
        token_info: TokenInfo = None,
        user: Pubkey = None,
        sol_amount: int = None,
        max_sol_cost: int = None,
        # Параметры для совместимости со старым API
        buyer_wallet: Pubkey = None,
        mint_address: Pubkey = None,
        bonding_curve: Pubkey = None,
        associated_bonding_curve: Pubkey = None,
        associated_user: Pubkey = None
    ) -> Instruction:
        """
        Создает инструкции для покупки токенов через pump.fun.
        Адаптировано из src/platforms/pumpfun/instruction_builder.py:75
        
        Args:
            token_info: Информация о токене
            user: Публичный ключ покупателя
            sol_amount: Количество токенов для покупки
            max_sol_cost: Максимальная стоимость SOL с учетом slippage
            
        Compatibility args (старый API):
            buyer_wallet: Публичный ключ покупателя (алиас для user)
            mint_address: Mint адрес токена
            bonding_curve: Bonding curve адрес
            associated_bonding_curve: Associated bonding curve адрес
            associated_user: Associated user token account адрес

        Returns:
            Список инструкций (ATA создание + покупка)
        """
        # Обработка совместимости со старым API
        if token_info is  None:
            if buyer_wallet is not None:
                user = buyer_wallet
            if mint_address is not None and token_info is None:
                # Создаем минимальный TokenInfo из старых параметров
                try:
                    from ..core.token_info import TokenInfo
                except ImportError:
                    # Fallback для случаев когда относительный импорт не работает
                    import sys
                    import os
                    sys.path.append(os.path.dirname(os.path.dirname(__file__)))
                    from core.token_info import TokenInfo
                token_info = TokenInfo(
                    mint=mint_address,
                    bonding_curve=bonding_curve,
                    associated_bonding_curve=associated_bonding_curve,
                    name="Unknown",
                    symbol="UNK",
                    uri="",
                    user=user
                )

        logger.info(f"🔵 [START] build_buy_instruction: mint={token_info.mint}, sol_amount={sol_amount}")
        
        try:
            # Получаем все необходимые аккаунты
            logger.debug("Получение аккаунтов для buy инструкции...")
            #logger.info("///",user)
            logger.info("1")
            accounts_dict =  self.address_provider.get_buy_instruction_accounts(token_info, user)
            logger.debug(f"Получены аккаунты: {len(accounts_dict)} штук")
            logger.info(f"1   { sol_amount}  ////////////{max_sol_cost}")
            # Создаем только buy инструкцию (ATA создается отдельно в SimpleBuyer)
            logger.debug("Создание buy инструкции...")
            buy_instruction = self._create_buy_instruction(
                accounts_dict=accounts_dict,
                user=user,
                sol_amount=sol_amount,
                max_sol_cost=int(max_sol_cost)
            )
            logger.info("1")
            logger.debug("Buy инструкция создана успешно")
            
            logger.info(f"🟢 [END] build_buy_instruction успешно завершен")
            return buy_instruction
            
        except Exception as e:
            logger.error(f"🔴 [ERROR] build_buy_instruction: {e}")
            raise
    
    def _create_buy_instruction(
        self,
        accounts_dict: dict,
        user: Pubkey,
        sol_amount: int,
        max_sol_cost: int
    ) -> Instruction:
        """
        Создает buy инструкцию с правильным набором аккаунтов.
        Адаптировано из src/platforms/pumpfun/instruction_builder.py:100
        """
        logger.debug(f"🔵 [START] _create_buy_instruction")
        logger.debug(f"Входные параметры:")
        logger.debug(f"  accounts_dict: {len(accounts_dict)} аккаунтов")
        logger.debug(f"  user: {user}")
        logger.debug(f"  sol_amount: {sol_amount}")
        logger.debug(f"  max_sol_cost: {max_sol_cost}")
        
        try:
            # Проверяем входные параметры на None
            if sol_amount is None:
                raise ValueError("sol_amount не может быть None")
            if max_sol_cost is None:
                raise ValueError("max_sol_cost не может быть None")
            
            # Данные инструкции: discriminator + sol_amount + max_sol_cost
            logger.debug("Создание instruction_data...")
            logger.debug(f"BUY_DISCRIMINATOR: {BUY_DISCRIMINATOR}")
            logger.debug(f"sol_amount: {sol_amount} (type: {type(sol_amount)})")
            logger.debug(f"max_sol_cost: {max_sol_cost} (type: {type(max_sol_cost)})")
            
            instruction_data = (
                BUY_DISCRIMINATOR +
                sol_amount.to_bytes(8, 'little') +
                max_sol_cost.to_bytes(8, 'little')
            )
            logger.debug("instruction_data создан успешно")
            
            # Аккаунты согласно реальной структуре (ТОЧНО 16 аккаунтов)
            # Основано на анализе реальных pump.fun транзакций
            logger.debug("Создание списка аккаунтов...")
            logger.info("🔍 Проверка accounts_dict на None значения:")
            for key, value in accounts_dict.items():
                logger.info(f"  {key}: {value} (type: {type(value)})")
                if value is None:
                    raise Exception(f"accounts_dict['{key}'] is None - это вызывает ошибку 'cannot convert NoneType object to bytes'")


            accounts = [
            AccountMeta(pubkey=accounts_dict["global"], is_signer=False, is_writable=False),                                                    # 1: global
            AccountMeta(pubkey=accounts_dict["fee"], is_signer=False, is_writable=True),                                                       # 2: fee_recipient
            AccountMeta(pubkey=accounts_dict["mint"], is_signer=False, is_writable=False),                                                     # 3: mint
            AccountMeta(pubkey=accounts_dict["bonding_curve"], is_signer=False, is_writable=True),                                            # 4: bonding_curve
            AccountMeta(pubkey=accounts_dict["associated_bonding_curve"], is_signer=False, is_writable=True),                                 # 5: associated_bonding_curve
            AccountMeta(pubkey=accounts_dict["user_token_account"], is_signer=False, is_writable=True),                                       # 6: associated_user
            AccountMeta(pubkey=user, is_signer=True, is_writable=True),                                                                       # 7: user (SIGNER!)
            AccountMeta(pubkey=accounts_dict["system_program"], is_signer=False, is_writable=False),                                          # 8: system_program
            AccountMeta(pubkey=accounts_dict["token_program"], is_signer=False, is_writable=False),                                           # 9: token_program
            AccountMeta(pubkey=accounts_dict["creator_vault"], is_signer=False, is_writable=True),      # 10: creator_vault
            AccountMeta(pubkey=Pubkey.from_string("Ce6TQqeHC9p8KetsN6JsjHK7UTZk7nasjjnr7XxXp9F1"), is_signer=False, is_writable=False),      # 11: event_authority
            AccountMeta(pubkey=Pubkey.from_string("6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"), is_signer=False, is_writable=False),      # 12: pump_program
            AccountMeta(pubkey=accounts_dict["global_volume_accumulator"], is_signer=False, is_writable=True),                                 # 13: global_volume_accumulator (PDA)
            AccountMeta(pubkey=accounts_dict["user_volume_accumulator"], is_signer=False, is_writable=True),                                   # 14: user_volume_accumulator (PDA)
            AccountMeta(pubkey=Pubkey.from_string("8Wf5TiAheLUqBrKXeYg2JtAFFMWtKdG2BSFgqUcPVwTt"), is_signer=False, is_writable=False),      # 15: fee config account
            AccountMeta(pubkey=Pubkey.from_string("pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ"), is_signer=False, is_writable=False),      # 16: fee_config_program
            ]
            
            instruction = Instruction(
                program_id=PUMP_PROGRAM_ID,
                accounts=accounts,
                data=instruction_data
            )
            
            # Детальное логирование для диагностики
            logger.info(f"🔍 ДИАГНОСТИКА BUY ИНСТРУКЦИИ:")
            logger.info(f"📊 Количество аккаунтов: {len(accounts)}")
            for i, account in enumerate(accounts):
                logger.info(f"  [{i+1:2d}] {str(account.pubkey)} (signer={account.is_signer}, writable={account.is_writable})")
            
            logger.info(f"📦 Размер данных инструкции: {len(instruction_data)} байт")
            logger.info(f"🏷️  Discriminator: {instruction_data[:8].hex()}")
            logger.info(f"💰 SOL amount: {sol_amount}")
            logger.info(f"💸 Max SOL cost: {max_sol_cost}")
            
            logger.debug(f"🟢 [END] _create_buy_instruction успешно завершен")

            return instruction
            
        except Exception as e:
            logger.error(f"🔴 [ERROR] _create_buy_instruction: {e}")
            logger.error(f"Детали ошибки: {type(e).__name__}: {str(e)}")
            raise

    def build_sell_instruction(
        self,
        token_info: TokenInfo,
        user: Pubkey,
        token_amount: int,
        min_sol_output: int
    ) -> Instruction:
        """
        Создает инструкцию продажи токенов через pump.fun.
        Адаптировано из src/platforms/pumpfun/instruction_builder.py:150

        Args:
            token_info: Информация о токене
            user: Публичный ключ продавца
            token_amount: Количество токенов для продажи
            min_sol_output: Минимальное количество SOL с учетом slippage

        Returns:
            Solana инструкция для продажи
        """
        logger.info("build_sell_instruction 1")
        logger.info(f"Создание sell инструкции: mint={token_info.mint}, token_amount={token_amount}")

        # Получаем все необходимые аккаунты
        logger.info("build_sell_instruction 2")
        #accounts_dict = self.address_provider.get_buy_instruction_accounts(token_info, user)
        accounts_dict = self.address_provider.get_sell_instruction_accounts(token_info, user)
        logger.info("build_sell_instruction 3")

        print()
        # Данные инструкции: discriminator + token_amount + min_sol_output
        instruction_data = (
            SELL_DISCRIMINATOR +
            token_amount.to_bytes(8, 'little') +
            min_sol_output.to_bytes(8, 'little')
        )
        logger.info("build_sell_instruction 4" )

        # ИСПРАВЛЕННАЯ СТРУКТУРА SELL ИНСТРУКЦИИ (12 аккаунтов)
        # Основана на успешной транзакции с правильными аккаунтами
        accounts = [
            AccountMeta(pubkey=accounts_dict["global"], is_signer=False, is_writable=False),  # 0: global
            AccountMeta(pubkey=Pubkey.from_string("CebN5WGQ4jvEPvsVU4EoHEpgzq1VV7AbicfhtW4xC9iM"), is_signer=False, is_writable=True),  # 1: fee_recipient (фиксированный)
            AccountMeta(pubkey=accounts_dict["mint"], is_signer=False, is_writable=False),  # 2: mint
            AccountMeta(pubkey=accounts_dict["bonding_curve"], is_signer=False, is_writable=True),  # 3: bonding_curve
            AccountMeta(pubkey=accounts_dict["associated_bonding_curve"], is_signer=False, is_writable=True),  # 4: associated_bonding_curve
            AccountMeta(pubkey=Pubkey.from_string("Du1MuPaRfa5grXMFDdFN2EEf3csuRYo827nAjoALRDxh"), is_signer=False, is_writable=True),  # 5: associated_user (из успешной транзакции)
            AccountMeta(pubkey=user, is_signer=True, is_writable=True),  # 6: user (наш кошелек подписывает)
            AccountMeta(pubkey=accounts_dict["system_program"], is_signer=False, is_writable=False),  # 7: system_program
            AccountMeta(pubkey=self._derive_creator_vault(), is_signer=False, is_writable=True),  # 8: creator_vault (правильный)
            AccountMeta(pubkey=accounts_dict["token_program"], is_signer=False, is_writable=False),  # 9: token_program
            AccountMeta(pubkey=accounts_dict["event_authority"], is_signer=False, is_writable=False),  # 10: event_authority
            AccountMeta(pubkey=accounts_dict["program"], is_signer=False, is_writable=False),  # 11: program
        ]
        
        # Детальное логирование структуры инструкции
        logger.info(f"🔍 СТРУКТУРА SELL ИНСТРУКЦИИ ({len(accounts)} аккаунтов):")
        for i, account in enumerate(accounts):
            writable = "WRITABLE" if account.is_writable else "readonly "
            signer = "SIGNER  " if account.is_signer else "        "
            logger.info(f"   [{i:2d}] {writable} {signer} {account.pubkey}")

        instruction = Instruction(
            program_id=PUMP_PROGRAM_ID,
            accounts=accounts,
            data=instruction_data
        )
                
        # Детальное логирование для диагностики
        logger.info(f"🔍 ДИАГНОСТИКА BUY ИНСТРУКЦИИ:")
        logger.info(f"📊 Количество аккаунтов: {len(accounts)}")
        for i, account in enumerate(accounts):
            logger.info(f"  [{i+1:2d}] {str(account.pubkey)}... (signer={account.is_signer}, writable={account.is_writable})")
                
        logger.info(f"📦 Размер данных инструкции: {len(instruction_data)} байт")
        logger.info(f"🏷️  Discriminator: {instruction_data[:8].hex()}")
        logger.info(f"💰 SOL amount: {sol_amount}")
        logger.info(f"💸 Max SOL cost: {max_sol_cost}")
                
        logger.debug(f"🟢 [END] _create_buy_instruction успешно завершен")
        return instruction

    def build_sell_instruction(
        self,
        token_info: TokenInfo,
        user: Pubkey,
        token_amount: int,
        min_sol_output: int
    ) -> Instruction:
        """
        Создает инструкцию продажи токенов через pump.fun.
        Адаптировано из src/platforms/pumpfun/instruction_builder.py:150

        Args:
            token_info: Информация о токене
            user: Публичный ключ продавца
            token_amount: Количество токенов для продажи
            min_sol_output: Минимальное количество SOL с учетом slippage

        Returns:
            Solana инструкция для продажи
        """
        logger.info("build_sell_instruction 1")
        logger.info(f"Создание sell инструкции: mint={token_info.mint}, token_amount={token_amount}")

        # Получаем все необходимые аккаунты
        logger.info("build_sell_instruction 2")
        accounts_dict = self.address_provider.get_sell_instruction_accounts(token_info, user)
        logger.info("build_sell_instruction 3")

        # Данные инструкции: discriminator + token_amount + min_sol_output
        instruction_data = (
            SELL_DISCRIMINATOR +
            token_amount.to_bytes(8, 'little') +
            min_sol_output.to_bytes(8, 'little')
        )
        logger.info("build_sell_instruction 4" )

        # Создаем аккаунты для sell инструкции (14 аккаунтов: 12 основных + 2 новых)
        accounts = [
            AccountMeta(pubkey=accounts_dict["global"], is_signer=False, is_writable=False),  # 0
            AccountMeta(pubkey=accounts_dict["fee"], is_signer=False, is_writable=True),  # 1 - fee_recipient
            AccountMeta(pubkey=accounts_dict["mint"], is_signer=False, is_writable=False),  # 2
            AccountMeta(pubkey=accounts_dict["bonding_curve"], is_signer=False, is_writable=True),  # 3
            AccountMeta(pubkey=accounts_dict["associated_bonding_curve"], is_signer=False, is_writable=True),  # 4
            AccountMeta(pubkey=accounts_dict["associated_user"], is_signer=False, is_writable=True),  # 5 - АТА токена
            AccountMeta(pubkey=accounts_dict["user"], is_signer=True, is_writable=True),  # 6
            AccountMeta(pubkey=accounts_dict["system_program"], is_signer=False, is_writable=False),  # 7
            AccountMeta(pubkey=accounts_dict["creator_vault"], is_signer=False, is_writable=True),  # 8
            AccountMeta(pubkey=accounts_dict["token_program"], is_signer=False, is_writable=False),  # 9
            AccountMeta(pubkey=accounts_dict["event_authority"], is_signer=False, is_writable=False),  # 10
            AccountMeta(pubkey=accounts_dict["program"], is_signer=False, is_writable=False),  # 11
            AccountMeta(pubkey=accounts_dict["global_volume_accumulator"], is_signer=False, is_writable=True),  # 12 - фиксированный
            AccountMeta(pubkey=accounts_dict["fee_config"], is_signer=False, is_writable=False),  # 13 - фиксированный
        ]
            
        # Детальное логирование структуры инструкции
        logger.info(f"🔍 СТРУКТУРА SELL ИНСТРУКЦИИ ({len(accounts)} аккаунтов):")
        for i, account in enumerate(accounts):
            writable = "WRITABLE" if account.is_writable else "readonly "
            signer = "SIGNER  " if account.is_signer else "        "
            logger.info(f"   [{i:2d}] {writable} {signer} {account.pubkey}")
                
        instruction = Instruction(
            program_id=PUMP_PROGRAM_ID,
            accounts=accounts,
            data=instruction_data
        )
                
        logger.info(f"✅ Sell инструкция создана с 12 аккаунтами (официальная структура IDL)")
        return instruction
    
    def build_pump_amm_sell_instruction(
        self,
        token_info: TokenInfo,
        user: Pubkey,
        token_amount: int,
        min_sol_output: int,
        pump_fun_amm_market: Pubkey,
        pool_base_token_account: Pubkey,
        pool_quote_token_account: Pubkey,
        coin_creator_vault_ata: Pubkey,
        coin_creator_vault_authority: Pubkey
    ) -> Instruction:
        """
        Создает PUMP AMM sell инструкцию по образцу manual_sell_pumpswap.py
        18 аккаунтов, discriminator 33e685a4017f83ad
        """
        from .address_provider import PUMP_AMM_PROGRAM_ID
        
        logger.info(f"🔧 Создание PUMP AMM sell инструкции: mint={token_info.mint}, amount={token_amount}")
        
        # Получаем 18 аккаунтов для PUMP AMM
        accounts = self.address_provider.get_pump_amm_sell_accounts(
            token_info, user, pump_fun_amm_market,
            pool_base_token_account, pool_quote_token_account,
            coin_creator_vault_ata, coin_creator_vault_authority
        )
        
        # Данные инструкции: discriminator + token_amount + min_sol_output
        instruction_data = (
            SELL_DISCRIMINATOR +
            token_amount.to_bytes(8, 'little') +
            min_sol_output.to_bytes(8, 'little')
        )
        
        # Логирование структуры
        logger.info(f"🔍 PUMP AMM SELL ИНСТРУКЦИЯ ({len(accounts)} аккаунтов):")
        for i, account in enumerate(accounts):
            writable = "WRITABLE" if account.is_writable else "readonly "
            signer = "SIGNER  " if account.is_signer else "        "
            logger.info(f"   [{i:2d}] {writable} {signer} {account.pubkey}")
        
        instruction = Instruction(
            program_id=PUMP_AMM_PROGRAM_ID,
            accounts=accounts,
            data=instruction_data
        )
        
        logger.info(f"✅ PUMP AMM sell инструкция создана с 18 аккаунтами")
        return instruction

    def calculate_slippage_amounts(self, base_amount: int, slippage_percent: float) -> tuple[int, int]:
        """
        Рассчитывает минимальные и максимальные суммы с учетом slippage.

        Args:
            base_amount: Базовая сумма
            slippage_percent: Процент slippage (например, 5.0 для 5%)

        Returns:
            Tuple (min_amount, max_amount)
        """
        slippage_multiplier = slippage_percent / 100.0
        min_amount = float(base_amount * (1.0 - slippage_multiplier))
        max_amount = float(base_amount * (1.0 + slippage_multiplier))

        logger.debug(f"Slippage расчет: base={base_amount}, slippage={slippage_percent}%, min={min_amount}, max={max_amount}")
        return min_amount, max_amount
    
    def build_create_ata_instruction(
        self,
        payer: Pubkey,
        owner: Pubkey,
        mint: Pubkey,
        ata_address: Pubkey = None
    ) -> Instruction:
        """
        Создает инструкцию для создания Associated Token Account.
        Совместимость с старым API.

        Args:
            payer: Кто платит за создание аккаунта
            owner: Владелец токен аккаунта
            mint: Mint адрес токена
            ata_address: ATA адрес (игнорируется, для совместимости)

        Returns:
            Solana инструкция для создания ATA
        """
        logger.info(f"Создание ATA инструкции: owner={owner}, mint={mint}")
        
        return create_associated_token_account(
            payer=payer,
            owner=owner,
            mint=mint
        )

    def _derive_creator_vault(self) -> Pubkey:
        """Derive the creator vault PDA for BILLY token."""
        # BILLY token creator address
        creator = Pubkey.from_string("9VSfTQhjUqBQXkadq2mzvdX6o2yMQpJQj6W53GC3ws2B")
        creator_vault, _ = Pubkey.find_program_address(
            [b"creator-vault", bytes(creator)], 
            PUMP_PROGRAM_ID
        )
        return creator_vault


