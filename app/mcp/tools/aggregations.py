from app.schemas.query import Aggregate, AggregateInput, CountInput
from app.services import Services


async def count_documents(services: Services, args: CountInput) -> Aggregate:
    return await services.queries.count(args)


async def aggregate_documents(services: Services, args: AggregateInput) -> Aggregate:
    return await services.queries.aggregate(args)
