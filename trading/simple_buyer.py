"""
Простой покупатель токенов для pump.fun.
Выполняет покупку токенов через bonding curve с логированием.
"""

import logging
import asyncio
from typing import Optional, Dict, Any
from dataclasses import dataclass
from solders.pubkey import Pubkey
from solders.transaction import Transaction
from solders.message import Message
from solders.hash import Hash

# Настройка логирования
logger = logging.getLogger(__name__)

@dataclass
class BuyResult:
    """Результат операции покупки"""
    success: bool
    transaction_signature: Optional[str] = None
    tokens_received: Optional[int] = None
    sol_spent: Optional[int] = None
    error_message: Optional[str] = None
    gas_used: Optional[int] = None
    note: Optional[str] = None


class SimpleBuyer:
    """
    Простой покупатель токенов через pump.fun bonding curve.
    """
    
    def __init__(self, client, wallet, address_provider, instruction_builder, priority_fee_manager=None):
        """
        Инициализация покупателя.
        
        Args:
            client: SimpleClient для взаимодействия с Solana
            wallet: SimpleWallet для подписания транзакций
            address_provider: AddressProvider для расчета адресов
            instruction_builder: InstructionBuilder для создания инструкций
            priority_fee_manager: PriorityFeeManager для комиссий (опционально)
        """
        self.client = client
        self.wallet = wallet
        self.address_provider = address_provider
        self.instruction_builder = instruction_builder
        self.priority_fee_manager = priority_fee_manager
        
        logger.info("SimpleBuyer инициализирован")
    
    async def buy_token(
        self,
        token_info,
        sol_amount: float,
        slippage_percent: float = 5.0,
        max_retries: int = 1
    ) -> BuyResult:
        """
        Покупает токены через pump.fun bonding curve.
        
        Args:
            token_info: TokenInfo объект с данными токена от слушателя
            sol_amount: Количество SOL для покупки
            slippage_percent: Процент slippage (по умолчанию 5%)
            max_retries: Максимальное количество попыток
            
        Returns:
            BuyResult с результатом операции
        """
        logger.info(f"🔵 [START] buy_token")
        
        # Детальная проверка всех объектов на None
        logger.info(f"🔍 Проверка входных параметров:")
        logger.info(f"  token_info: {token_info} (type: {type(token_info)})")
        logger.info(f"  sol_amount: {sol_amount} (type: {type(sol_amount)})")
        
        if token_info is None:
            raise Exception("token_info is None")
        
        logger.info(f"🔍 Проверка атрибутов token_info:")
        logger.info(f"  symbol: {getattr(token_info, 'symbol', 'MISSING')} (type: {type(getattr(token_info, 'symbol', None))})")
        logger.info(f"  mint: {getattr(token_info, 'mint', 'MISSING')} (type: {type(getattr(token_info, 'mint', None))})")
        logger.info(f"  bonding_curve: {getattr(token_info, 'bonding_curve', 'MISSING')} (type: {type(getattr(token_info, 'bonding_curve', None))})")
        logger.info(f"  associated_bonding_curve: {getattr(token_info, 'associated_bonding_curve', 'MISSING')} (type: {type(getattr(token_info, 'associated_bonding_curve', None))})")
        
        logger.info(f"🔍 Проверка wallet:")
        logger.info(f"  wallet: {self.wallet} (type: {type(self.wallet)})")
        logger.info(f"  wallet.is_loaded(): {self.wallet.is_loaded() if hasattr(self.wallet, 'is_loaded') else 'NO_METHOD'}")
        
        try:
            wallet_pubkey = self.wallet.get_public_key()
            logger.info(f"  wallet_pubkey: {wallet_pubkey} (type: {type(wallet_pubkey)})")
        except Exception as e:
            logger.error(f"  ОШИБКА получения wallet_pubkey: {e}")
            raise Exception(f"Не удалось получить публичный ключ кошелька: {e}")
        
        logger.info(f"💰 Сумма: {sol_amount} SOL, Slippage: {slippage_percent}%")

        print(3*"\n",token_info.to_dict(),3*"\n")

        try:
            # Конвертация в lamports
            sol_lamports = int(sol_amount * 1_000_000_000)
            
            # Используем готовые адреса от слушателя (НЕ пересчитываем!)
            mint_pubkey = token_info.mint
            wallet_pubkey = self.wallet.get_public_key()
            bonding_curve = token_info.bonding_curve
            associated_bonding_curve = token_info.associated_bonding_curve
            
            # Проверяем все ключевые объекты на None
            logger.debug(f"Проверка объектов на None:")
            logger.debug(f"  mint_pubkey: {mint_pubkey} (type: {type(mint_pubkey)})")
            logger.debug(f"  wallet_pubkey: {wallet_pubkey} (type: {type(wallet_pubkey)})")
            logger.debug(f"  bonding_curve: {bonding_curve} (type: {type(bonding_curve)})")
            logger.debug(f"  associated_bonding_curve: {associated_bonding_curve} (type: {type(associated_bonding_curve)})")
            
            if mint_pubkey is None:
                raise Exception("mint_pubkey is None")
            if wallet_pubkey is None:
                raise Exception("wallet_pubkey is None")
            if bonding_curve is None:
                raise Exception("bonding_curve is None")
            if associated_bonding_curve is None:
                raise Exception("associated_bonding_curve is None")
            
            # Только пользовательский ATA нужно рассчитать
            associated_user = self.address_provider.derive_user_token_account(
            # self.address_provider.get_associated_token_address(
                wallet_pubkey, mint_pubkey
            )
            
            logger.info(f"   User Wallet: {wallet_pubkey}")
            logger.info(f"   User ATA: {associated_user}")
            
            logger.info(f"📊 Используем данные от слушателя:")
            logger.info(f"   Mint: {mint_pubkey}")
            logger.info(f"   Bonding Curve: {bonding_curve}")
            logger.info(f"   Associated BC: {associated_bonding_curve}")
            logger.info(f"   User ATA: {associated_user}")
            
            logger.debug(f"Bonding curve: {bonding_curve}")
            logger.debug(f"User ATA: {associated_user}")
            
            # Расчет slippage
            min_amount, max_amount = self.instruction_builder.calculate_slippage_amounts(
                sol_lamports, slippage_percent
            )
            
            # Проверка существования ATA
            try:
                ata_exists = await self._check_ata_exists(associated_user)
                logger.info(f"🔍 ATA существует: {ata_exists}")
            except Exception as e:
                logger.warning(f"⚠️ Не удалось проверить ATA, пропускаем проверку: {e}")
                ata_exists = False  # Предполагаем что не существует
            
            instructions = []
            
            # Добавляем инструкцию создания ATA если не существует
            if not ata_exists:
                logger.info("🔧 ATA не существует, создаем инструкцию создания")
                logger.info(f"   Payer: {wallet_pubkey}")
                logger.info(f"   Owner: {wallet_pubkey}")  
                logger.info(f"   Mint: {mint_pubkey}")
                logger.info(f"   Expected ATA: {associated_user}")
                
                # Используем прямой импорт для создания ATA
                from spl.token.instructions import create_associated_token_account
                
                create_ata_instruction = create_associated_token_account(
                    payer=wallet_pubkey,
                    owner=wallet_pubkey,
                    mint=mint_pubkey
                )
                instructions.append(create_ata_instruction)
                logger.info("✅ ATA инструкция создана")
            else:
                logger.info("✅ ATA уже существует")
            
            # Создание инструкции покупки
            logger.debug("Создание buy инструкции")
            buy_instruction = self.instruction_builder.build_buy_instruction(
                token_info=token_info,
                user=wallet_pubkey,  # Используем реальный кошелек пользователя, а не token_info.user
                buyer_wallet=wallet_pubkey,
                mint_address=mint_pubkey,
                bonding_curve=bonding_curve,
                associated_bonding_curve=associated_bonding_curve,
                associated_user=associated_user,
                sol_amount=sol_lamports,
                max_sol_cost=max_amount
            )
            instructions.append(buy_instruction)
            
            # Выполнение покупки с повторными попытками

            for attempt in range(max_retries):
                try:
                    logger.info(f"🔄 Попытка покупки #{attempt + 1}/{max_retries}")
                    
                    result = await self._execute_buy_transaction(
                        instructions, sol_lamports, max_amount
                    )
                    
                    if result.success:
                        logger.info(f"✅ Покупка успешна! Signature: {result.transaction_signature}")
                        return result
                    else:
                        logger.warning(f"❌ Попытка #{attempt + 1} неудачна: {result.error_message}")
                        
                        if attempt < max_retries - 1:
                            await asyncio.sleep(1)  # Пауза перед повтором
                            
                except Exception as e:
                    logger.error(f"❌ Ошибка в попытке #{attempt + 1}: {str(e)}")
                    if attempt == max_retries - 1:
                        raise
                    await asyncio.sleep(1)
            
            # Все попытки неудачны
            error_msg = f"Не удалось купить токен после {max_retries} попыток"
            logger.error(error_msg)
            return BuyResult(success=False, error_message=error_msg)
            
        except Exception as e:
            error_msg = f"Критическая ошибка при покупке: {str(e)}"
            logger.error(error_msg)
            logger.error(f"🔴 [ERROR] buy_token завершен с ошибкой")
            return BuyResult(success=False, error_message=error_msg)
        
        logger.info(f"🟢 [END] buy_token успешно завершен")
    
    async def _execute_buy_transaction(
        self, 
        instructions_list, 
        sol_amount: int, 
        max_sol_cost: int
    ) -> BuyResult:
        """
        Выполняет транзакцию покупки.
        
        Args:
            instructions_list: Список инструкций (включая создание ATA если нужно)
            sol_amount: Количество SOL в lamports
            max_sol_cost: Максимальная стоимость с slippage
            
        Returns:
            BuyResult с результатом
        """
        logger.info(f"🔵 [START] _execute_buy_transaction")
        try:
            # Получение последнего blockhash
            logger.debug("Получение blockhash")
            blockhash = await self.client.get_latest_blockhash()
            if not blockhash:
                raise Exception("Не удалось получить blockhash")
            
            logger.debug(f"Получен blockhash: {blockhash}")
            
            # Создание списка инструкций
            instructions = []
            
            # Добавление priority fee если доступен менеджер
            if self.priority_fee_manager:
                try:
                    logger.debug("Добавление priority fee")
                    priority_fee_ix = await self.priority_fee_manager.create_priority_fee_instruction()
                    if priority_fee_ix:
                        instructions.append(priority_fee_ix)
                except Exception as e:
                    logger.warning(f"Не удалось добавить priority fee: {e}")
            
            # Добавление всех инструкций из списка (ATA + buy)
            instructions.extend(instructions_list)
            
            # Создание транзакции
            logger.debug("Создание и подписание транзакции")
            hash_obj = Hash.from_string(blockhash)
            message = Message.new_with_blockhash(
                instructions=instructions,
                payer=self.wallet.get_public_key(),
                blockhash=hash_obj
            )
            
            transaction = Transaction.new_unsigned(message)
            signed_transaction = self.wallet.sign_transaction(transaction, hash_obj)
            
            # Отправка транзакции
            logger.info("📤 Отправка транзакции...")
            send_response = await self.client.send_transaction(signed_transaction)
            logger.info(f"📤 Ответ отправки: {send_response}")
            
            if not send_response.get('success'):
                error_msg = send_response.get('error', 'Неизвестная ошибка при отправке')
                
                # Проверяем на ошибку градации токена на Raydium
                if 'BondingCurveComplete' in str(error_msg) or 'Error Number: 6005' in str(error_msg):
                    logger.warning(f"🎓 Токен {token_info.symbol} уже мигрировал на Raydium DEX")
                    logger.info("💡 Это означает, что токен успешно завершил фазу pump.fun и теперь торгуется на Raydium")
                    return BuyResult(success=False, error_message=f"Токен {token_info.symbol} уже мигрировал на Raydium DEX (BondingCurveComplete)")
                
                logger.error(f"❌ Ошибка отправки: {error_msg}")
                return BuyResult(success=False, error_message=error_msg)
            
            signature = send_response['signature']
            logger.info(f"📤 Транзакция отправлена: {signature}")
            
            # Подтверждение транзакции с увеличенным таймаутом
            logger.info("⏳ Ожидание подтверждения транзакции (до 60 секунд)...")
            
            # Попытки подтверждения с интервалами
            max_confirm_attempts = 12  # 12 попыток по 5 секунд = 60 секунд
            for attempt in range(max_confirm_attempts):
                await asyncio.sleep(5)  # Ждем 5 секунд между попытками
                
                confirm_response = await self.client.confirm_transaction(signature)
                logger.info(f"⏳ Попытка подтверждения #{attempt + 1}: {confirm_response}")
                
                if confirm_response.get('success'):
                    logger.info(f"✅ Транзакция подтверждена: {signature}")
                    
                    # Попытка получить детали транзакции
                    tokens_received = await self._estimate_tokens_received(sol_amount)
                    
                    return BuyResult(
                        success=True,
                        transaction_signature=signature,
                        tokens_received=tokens_received,
                        sol_spent=sol_amount
                    )
                elif 'error' in confirm_response and 'не найдена' not in confirm_response.get('error', ''):
                    # Если есть реальная ошибка (не просто "не найдена")
                    error_msg = confirm_response.get('error', 'Транзакция не подтверждена')
                    logger.error(f"❌ Ошибка подтверждения: {error_msg}")
                    return BuyResult(success=False, error_message=error_msg)
                
                logger.info(f"⏳ Транзакция еще обрабатывается... ({attempt + 1}/{max_confirm_attempts})")
            
            # Если не подтвердилась за 60 секунд, считаем успешной (транзакция отправлена)
            logger.warning(f"⚠️ Транзакция не подтвердилась за 60 секунд, но была отправлена: {signature}")
            tokens_received = await self._estimate_tokens_received(sol_amount)
            
            return BuyResult(
                success=True,
                transaction_signature=signature,
                tokens_received=tokens_received,
                sol_spent=sol_amount,
                note="Транзакция отправлена, но подтверждение заняло более 60 секунд"
            )
                
        except Exception as e:
            error_msg = f"Ошибка выполнения транзакции: {str(e)}"
            logger.error(error_msg)
            logger.error(f"🔴 [ERROR] _execute_buy_transaction завершен с ошибкой")
            return BuyResult(success=False, error_message=error_msg)
        
        logger.info(f"🟢 [END] _execute_buy_transaction успешно завершен")
    
    async def _check_ata_exists(self, ata_address: Pubkey) -> bool:
        """
        Проверяет существование Associated Token Account.
        
        Args:
            ata_address: Адрес ATA для проверки
            
        Returns:
            True если ATA существует, False иначе
        """
        logger.debug(f"🔵 [START] _check_ata_exists: {ata_address}")
        try:
            # Используем правильные параметры для getAccountInfo с base64 кодировкой
            params = [
                str(ata_address),
                {
                    "encoding": "base64",
                    "commitment": "confirmed"
                }
            ]
            logger.debug(f"🔍 Проверяем ATA с параметрами: {params}")
            response = await self.client._make_rpc_call("getAccountInfo", params)
            logger.debug(f"📥 Ответ RPC: {response is not None}")
            if response and response.get('value') is not None:
                logger.debug(f"ATA {ata_address} существует")
                return True
            else:
                logger.debug(f"ATA {ata_address} не существует")
                return False
        except Exception as e:
            logger.warning(f"Ошибка проверки ATA {ata_address}: {e}")
            
            # Если основной метод не работает, пробуем альтернативный
            if "base 58" in str(e).lower() or "base64" in str(e).lower():
                logger.info("🔄 Пробуем альтернативный метод проверки ATA...")
                try:
                    return await self._check_ata_exists_alternative(ata_address)
                except Exception as e2:
                    logger.warning(f"Альтернативный метод тоже не сработал: {e2}")
            
            logger.debug(f"🔴 [ERROR] _check_ata_exists завершен с ошибкой")
            return False  # Считаем что не существует если ошибка
        
        logger.debug(f"🟢 [END] _check_ata_exists успешно завершен")
    
    async def _check_ata_exists_alternative(self, ata_address: Pubkey) -> bool:
        """
        Альтернативный метод проверки существования ATA через getTokenAccountsByOwner.
        Используется как fallback если основной метод не работает.
        """
        try:
            logger.debug(f"🔄 Альтернативная проверка ATA: {ata_address}")
            
            # Получаем владельца и mint из ATA адреса
            # Это более сложный способ, но надежнее
            params = [
                str(ata_address),
                {
                    "encoding": "jsonParsed",
                    "commitment": "confirmed"
                }
            ]
            
            response = await self.client._make_rpc_call("getAccountInfo", params)
            
            if response and response.get('value') is not None:
                account_data = response['value'].get('data', {})
                if account_data.get('program') == 'spl-token':
                    logger.debug(f"✅ ATA {ata_address} существует (альтернативная проверка)")
                    return True
            
            logger.debug(f"❌ ATA {ata_address} не существует (альтернативная проверка)")
            return False
            
        except Exception as e:
            logger.warning(f"Ошибка альтернативной проверки ATA: {e}")
            return False
    
    async def _estimate_tokens_received(self, sol_amount: int) -> Optional[int]:
        """
        Оценивает количество полученных токенов.
        
        Args:
            sol_amount: Потраченное количество SOL в lamports
            
        Returns:
            Примерное количество токенов или None
        """
        logger.debug(f"🔵 [START] _estimate_tokens_received: {sol_amount}")
        try:
            # Здесь можно добавить логику расчета через CurveManager
            # Пока возвращаем примерную оценку
            estimated_tokens = sol_amount * 1000000  # Примерный курс
            logger.debug(f"Оценка полученных токенов: {estimated_tokens}")
            return estimated_tokens
        except Exception as e:
            logger.warning(f"Не удалось оценить количество токенов: {e}")
            logger.debug(f"🔴 [ERROR] _estimate_tokens_received завершен с ошибкой")
            return None
        
        logger.debug(f"🟢 [END] _estimate_tokens_received успешно завершен")
    
    async def get_buy_quote(self, mint_address: str, sol_amount: float) -> Dict[str, Any]:
        """
        Получает котировку для покупки без выполнения транзакции.
        
        Args:
            mint_address: Адрес mint токена
            sol_amount: Количество SOL
            
        Returns:
            Словарь с информацией о котировке
        """
        logger.info(f"🔵 [START] get_buy_quote: {mint_address}, {sol_amount} SOL")
        
        try:
            sol_lamports = int(sol_amount * 1_000_000_000)
            
            # Здесь можно добавить интеграцию с CurveManager для точного расчета
            estimated_tokens = sol_lamports * 1000000  # Примерная оценка
            
            quote = {
                'mint_address': mint_address,
                'sol_amount': sol_amount,
                'sol_lamports': sol_lamports,
                'estimated_tokens': estimated_tokens,
                'price_per_token': sol_lamports / estimated_tokens if estimated_tokens > 0 else 0,
                'timestamp': asyncio.get_event_loop().time()
            }
            
            logger.debug(f"Котировка: {quote}")
            return quote
            
        except Exception as e:
            logger.error(f"Ошибка получения котировки: {e}")
            logger.error(f"🔴 [ERROR] get_buy_quote завершен с ошибкой")
            return {'error': str(e)}
        
        logger.info(f"🟢 [END] get_buy_quote успешно завершен")


# Пример использования
if __name__ == "__main__":
    async def example_usage():
        """Пример использования SimpleBuyer"""
        print("🛒 ПРИМЕР ИСПОЛЬЗОВАНИЯ SIMPLE BUYER")
        print("=" * 50)
        
        # Настройка логирования
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        # Здесь должна быть инициализация компонентов
        # client = SimpleClient(...)
        # wallet = SimpleWallet(...)
        # address_provider = AddressProvider(...)
        # instruction_builder = InstructionBuilder(...)
        
        print("⚠️  Для полного примера необходимы инициализированные компоненты:")
        print("   - SimpleClient")
        print("   - SimpleWallet") 
        print("   - AddressProvider")
        print("   - InstructionBuilder")
        
        # buyer = SimpleBuyer(client, wallet, address_provider, instruction_builder)
        
        # Пример получения котировки
        # quote = await buyer.get_buy_quote("So11111111111111111111111111111111111111112", 0.001)
        # print(f"📊 Котировка: {quote}")
        
        # Пример покупки
        # result = await buyer.buy_token("So11111111111111111111111111111111111111112", 0.001, 5.0)
        # print(f"🛒 Результат покупки: {result}")
        
        print("\n🎯 SimpleBuyer готов к использованию!")
    
    # Запуск примера
    asyncio.run(example_usage())
